"""Регламент: загрузка и запросы к API — через настоящий локальный HTTP-сервер."""
from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import aiohttp
import pytest
from aiogram.methods import SendMessage
from aiohttp import web

from bot import db, texts
from bot.config import DEFAULT_OPENCODE_BASE_URL, DEFAULT_OPENCODE_MODEL, load_config
from bot.handlers.rules import MAX_QUESTION_LENGTH, split_message
from bot.keyboards.callbacks import AdminCB, MenuCB
from bot.services import regulation as service
from bot.services.regulation import RegulationError, RegulationService

from .conftest import ADMIN, IVAN, OLGA

RULES = "1. Опоздание — фол.\n2. Оскорбление — удаление."


class FakeServer:
    """Google Docs и чат-API в одном лице."""

    def __init__(self) -> None:
        self.doc = {"text": "\ufeff" + RULES + "\n", "content_type": "text/plain"}
        self.llm_status = 200
        self.answer: str | None = "Фол."
        self.release = asyncio.Event()
        self.release.set()
        self.requests: list[tuple[dict, dict]] = []

    async def get_doc(self, request: web.Request) -> web.Response:
        assert request.match_info["doc_id"] == "doc"
        return web.Response(charset="utf-8", **self.doc)

    async def chat(self, request: web.Request) -> web.Response:
        self.requests.append((dict(request.headers), await request.json()))
        await self.release.wait()
        if self.llm_status != 200:
            return web.json_response({"error": "limit"}, status=self.llm_status)
        return web.json_response(
            {"choices": [{"message": {"role": "assistant", "content": self.answer}}]}
        )


@pytest.fixture
async def server(monkeypatch):
    fake = FakeServer()
    app = web.Application()
    app.router.add_get("/doc/{doc_id}", fake.get_doc)
    app.router.add_post("/v1/chat/completions", fake.chat)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    host, port = runner.addresses[0][:2]
    fake.url = f"http://{host}:{port}"
    monkeypatch.setattr(service, "DOC_EXPORT_URL", fake.url + "/doc/{doc_id}")
    yield fake
    fake.release.set()
    await runner.cleanup()


@pytest.fixture
def config(config, server):
    return replace(config, opencode_base_url=server.url + "/v1", opencode_model="m")


# ---------- загрузка ----------

async def test_refresh_saves_text(regulation, regulation_repo):
    assert await regulation_repo.get() is None
    await regulation.refresh()
    saved = await regulation_repo.get()
    assert saved.text == RULES  # без BOM и лишних переводов строк
    assert datetime.now(UTC) - saved.updated_at < timedelta(minutes=1)


@pytest.mark.parametrize(
    ("doc", "error"),
    [
        ({"text": "<html>Sign in", "content_type": "text/html"}, texts.REGULATION_ERR_NO_ACCESS),
        ({"text": "", "content_type": "text/plain", "status": 404}, texts.REGULATION_ERR_NO_ACCESS),
        ({"text": "\ufeff \n", "content_type": "text/plain"}, texts.REGULATION_ERR_EMPTY),
    ],
)
async def test_failed_refresh_keeps_previous_version(regulation, regulation_repo, server, doc, error):
    await regulation.refresh()
    before = await regulation_repo.get()
    server.doc = doc
    with pytest.raises(RegulationError) as e:
        await regulation.refresh()
    assert str(e.value) == error
    assert await regulation_repo.get() == before


async def test_refresh_without_doc_id(regulation_repo, config):
    async with aiohttp.ClientSession() as http:
        svc = RegulationService(regulation_repo, http, replace(config, google_doc_id=""))
        with pytest.raises(RegulationError, match="GOOGLE_DOC_ID"):
            await svc.refresh()


@pytest.mark.parametrize(("age_days", "refreshed"), [(None, True), (8, True), (6, False)])
async def test_weekly_refresh(regulation, regulation_repo, age_days, refreshed):
    if age_days is not None:
        await regulation_repo.save("старый", datetime.now(UTC) - timedelta(days=age_days))
    task = asyncio.create_task(regulation.run())
    await asyncio.sleep(0.2)
    task.cancel()
    assert (await regulation_repo.get()).text == (RULES if refreshed else "старый")


async def test_migration_from_v5(tmp_path):
    path = str(tmp_path / "bot.db")
    conn = await db.connect(path)
    await conn.execute("DROP TABLE regulation")
    await conn.execute("INSERT INTO users (user_id) VALUES (7)")
    await conn.execute("PRAGMA user_version = 5")
    await conn.commit()
    await conn.close()

    conn = await db.connect(path)
    async with conn.execute("SELECT COUNT(*) FROM regulation") as cur:
        assert (await cur.fetchone())[0] == 0
    async with conn.execute("SELECT user_id FROM users") as cur:
        assert (await cur.fetchone())[0] == 7
    async with conn.execute("PRAGMA user_version") as cur:
        assert (await cur.fetchone())[0] == db.CURRENT_SCHEMA_VERSION
    await conn.close()


# ---------- запрос к модели ----------

async def test_ask_sends_whole_regulation(regulation, server):
    await regulation.refresh()
    assert await regulation.ask("Штраф за опоздание?", "s-1") == "Фол."
    [(headers, body)] = server.requests
    assert headers["Authorization"] == "Bearer test-key"
    assert headers["x-opencode-session"] == "s-1"
    assert "aiohttp" not in headers["User-Agent"]
    assert body["model"] == "m"
    system, user = body["messages"]
    assert system["content"].endswith(RULES)
    assert user == {"role": "user", "content": "Штраф за опоздание?"}


async def test_ask_errors(regulation, server):
    await regulation.refresh()
    server.answer = None
    with pytest.raises(RegulationError, match="empty"):
        await regulation.ask("?", "s")
    server.llm_status = 429
    with pytest.raises(RegulationError, match="429"):
        await regulation.ask("?", "s")


# ---------- диалог судьи ----------

async def test_dialog(client, regulation, server):
    await regulation.refresh()
    server.answer = "Если фолов < 4 & нет удаления"
    await client.click(MenuCB(action="rules"), user_id=IVAN)
    assert client.texts()[-1] == texts.RULES_ENTER_QUESTION

    await client.message(IVAN)  # сообщение без текста
    assert client.texts()[-1] == texts.RULES_TEXT_EXPECTED
    await client.message(IVAN, text="а" * (MAX_QUESTION_LENGTH + 1))
    assert client.texts()[-1] == texts.RULES_TOO_LONG.format(limit=MAX_QUESTION_LENGTH)
    assert server.requests == []

    for question in ("Первый?", "Второй?"):  # следующий вопрос — без возврата в меню
        await client.message(IVAN, text=question)
        last = [m for m in client.session.sent if isinstance(m, SendMessage)][-1]
        assert (last.text, last.parse_mode) == (server.answer, None)
        assert last.reply_markup is not None
    assert [b["messages"][1]["content"] for _, b in server.requests] == ["Первый?", "Второй?"]


async def test_one_question_at_a_time_and_recovery_after_error(client, regulation, server):
    await regulation.refresh()
    await client.click(MenuCB(action="rules"), user_id=IVAN)
    server.release.clear()
    server.llm_status = 503
    first = asyncio.create_task(client.message(IVAN, text="Первый?"))
    async with asyncio.timeout(5):
        while not server.requests:
            await asyncio.sleep(0.01)
    await client.message(IVAN, text="Второй?")
    assert client.texts()[-1] == texts.RULES_BUSY
    server.release.set()
    await first
    assert client.texts()[-1] == texts.RULES_FAILED
    assert len(server.requests) == 1

    server.llm_status = 200
    await client.message(IVAN, text="Ещё раз?")
    assert client.texts()[-1] == "Фол."


async def test_unavailable_and_text_outside_dialog(client, server):
    await client.click(MenuCB(action="rules"), user_id=IVAN)
    assert client.texts() == [texts.RULES_UNAVAILABLE]
    await client.message(IVAN, text="Просто сообщение")
    assert client.texts() == [texts.RULES_UNAVAILABLE]
    assert server.requests == []


# ---------- админка ----------

async def test_admin_refresh_reports_result(client, regulation_repo, server):
    await client.click(AdminCB(action="regulation"))
    assert client.texts()[-1] == texts.REGULATION_NOT_LOADED
    await client.click(AdminCB(action="regulation_refresh"))
    assert client.texts()[-1].startswith(texts.REGULATION_UPDATED)
    assert (await regulation_repo.get()).text == RULES

    server.doc = {"text": "x", "content_type": "text/html"}
    await client.click(AdminCB(action="regulation_refresh"))
    assert client.texts()[-1].startswith("❌")
    assert (await regulation_repo.get()).text == RULES


async def test_admin_screen_closed_for_others(client, organizers_repo, regulation_repo):
    await organizers_repo.add(OLGA)
    for user_id in (IVAN, OLGA):
        await client.click(AdminCB(action="regulation"), user_id=user_id)
        await client.click(AdminCB(action="regulation_refresh"), user_id=user_id)
    assert client.texts() == []
    assert await regulation_repo.get() is None


# ---------- мелочи ----------

@pytest.mark.parametrize("text", ["слово " * 2000, "строка\n" * 1500, "а" * 9000, "коротко"])
def test_split_message(text):
    parts = split_message(text)
    assert all(0 < len(p) <= 4000 for p in parts)
    assert "".join("".join(parts).split()) == "".join(text.split())


def test_config_defaults_and_override(monkeypatch):
    monkeypatch.setattr("bot.config.load_dotenv", lambda: None)
    monkeypatch.setenv("BOT_TOKEN", "1:a")
    monkeypatch.setenv("ADMIN_IDS", str(ADMIN))
    for name in ("GOOGLE_DOC_ID", "OPENCODE_API_KEY", "OPENCODE_BASE_URL", "OPENCODE_MODEL"):
        monkeypatch.delenv(name, raising=False)
    config = load_config()  # старый .env без новых переменных не ломает запуск
    assert config.opencode_api_key == ""
    assert config.opencode_base_url == DEFAULT_OPENCODE_BASE_URL
    assert config.opencode_model == DEFAULT_OPENCODE_MODEL

    monkeypatch.setenv("OPENCODE_BASE_URL", "https://example.com/v1/")
    monkeypatch.setenv("OPENCODE_MODEL", "other")
    config = load_config()
    assert (config.opencode_base_url, config.opencode_model) == ("https://example.com/v1", "other")
