from __future__ import annotations

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNetworkError,
)

from bot.services import greetings as service

MSK = ZoneInfo("Europe/Moscow")
NOW = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
ADMIN, PLAYER = 1, 2


class FakeBot:
    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.errors: dict[tuple[str, int], Exception] = {}

    def _record(self, method: str, chat_id: int, *payload) -> None:
        if (method, chat_id) in self.errors:
            raise self.errors[method, chat_id]
        self.calls.append((method, chat_id, *payload))

    async def send_message(self, chat_id, text, **_):
        self._record("message", chat_id, text)

    async def send_photo(self, chat_id, photo, caption=None, **_):
        self._record("photo", chat_id, photo, caption)

    async def send_media_group(self, chat_id, media):
        self._record("album", chat_id, [m.media for m in media], media[0].caption)

    def to(self, chat_id: int) -> list[tuple]:
        return [c for c in self.calls if c[1] == chat_id]


@pytest.fixture
def bot():
    return FakeBot()


@pytest.fixture
def scheduler(bot, greetings_repo, users_repo):
    return service.GreetingScheduler(bot, greetings_repo, users_repo)


@pytest.fixture
async def add(greetings_repo, users_repo):
    await users_repo.upsert(PLAYER, "ivan", "Иван")

    async def _add(send_at=NOW, **kwargs):
        params = {"text": "<b>Ура</b>", "photos": ["a", "b"], "link": None} | kwargs
        return await greetings_repo.create(
            user_id=PLAYER, created_by=ADMIN, send_at=send_at, **params
        )

    return _add


# ---------- дата ----------

@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("31.12.2026 23:59", datetime(2026, 12, 31, 20, 59, tzinfo=UTC)),
        (" 31.12  23:59 ", datetime(2026, 12, 31, 20, 59, tzinfo=UTC)),
        ("1.1 0:00", datetime(2026, 12, 31, 21, 0, tzinfo=UTC)),
        ("29.12 14:59", datetime(2027, 12, 29, 11, 59, tzinfo=UTC)),  # уже прошло
        ("29.02 10:00", datetime(2028, 2, 29, 7, 0, tzinfo=UTC)),
        ("01.01.2020 10:00", datetime(2020, 1, 1, 7, 0, tzinfo=UTC)),
        ("31.02 10:00", None),
        ("31.12.2026 25:00", None),
        ("31.12.2026", None),
        ("завтра", None),
    ],
)
def test_parse_send_at(raw, expected):
    assert service.parse_send_at(raw, MSK, NOW) == expected


# ---------- доставка ----------

async def test_album_with_caption_and_link(bot):
    await service.deliver(
        bot, PLAYER, text="<b>Ура</b>", photos=["a", "b"], link="https://x.y/?a=1&b=2"
    )
    [(method, _, media, caption)] = bot.calls
    assert (method, media) == ("album", ["a", "b"])
    assert caption.startswith("<b>Ура</b>\n\n")
    assert 'href="https://x.y/?a=1&amp;b=2"' in caption


async def test_one_photo_and_no_photos(bot):
    await service.deliver(bot, PLAYER, text="t", photos=["a"], link=None)
    await service.deliver(bot, PLAYER, text="t", photos=[], link=None)
    assert bot.calls == [("photo", PLAYER, "a", "t"), ("message", PLAYER, "t")]


async def test_long_text_goes_after_photos(bot):
    text = "я" * 1025
    await service.deliver(bot, PLAYER, text=text, photos=["a", "b"], link=None)
    assert bot.calls == [
        ("album", PLAYER, ["a", "b"], None),
        ("message", PLAYER, text),
    ]


async def test_markup_does_not_count_towards_caption_limit(bot):
    text = f"<b>{'&amp;' * 1024}</b>"
    await service.deliver(bot, PLAYER, text=text, photos=["a"], link=None)
    assert bot.calls == [("photo", PLAYER, "a", text)]


# ---------- планировщик ----------

async def test_sends_only_when_due_and_only_once(scheduler, bot, add, greetings_repo):
    gid = await add(send_at=NOW)
    await scheduler.process_due(NOW - timedelta(seconds=1))
    assert bot.calls == []

    await scheduler.process_due(NOW)
    await scheduler.process_due(NOW + timedelta(minutes=1))
    assert bot.to(PLAYER) == [("album", PLAYER, ["a", "b"], "<b>Ура</b>")]
    assert len(bot.to(ADMIN)) == 1  # отчёт автору
    assert (await greetings_repo.get(gid)).status == "sent"


async def test_cancelled_is_not_sent(scheduler, bot, add, greetings_repo):
    gid = await add()
    assert await greetings_repo.cancel(gid)
    await scheduler.process_due(NOW)
    assert bot.calls == []
    assert not await greetings_repo.cancel(gid)


async def test_blocked_recipient_reported(scheduler, bot, add, greetings_repo, users_repo):
    gid = await add()
    bot.errors["album", PLAYER] = TelegramForbiddenError(method=None, message="blocked")
    await scheduler.process_due(NOW)
    assert (await greetings_repo.get(gid)).status == "failed"
    assert (await users_repo.get(PLAYER)).is_blocked
    assert "заблокировал" in bot.to(ADMIN)[0][2]


async def test_banned_recipient_is_skipped(scheduler, bot, add, users_repo):
    await add()
    await users_repo.set_banned(PLAYER, True)
    await scheduler.process_due(NOW)
    assert bot.to(PLAYER) == []
    assert len(bot.to(ADMIN)) == 1


async def test_network_error_is_retried_later(scheduler, bot, add, greetings_repo):
    gid = await add()
    bot.errors["album", PLAYER] = TelegramNetworkError(method=None, message="down")
    await scheduler.process_due(NOW)
    assert (await greetings_repo.get(gid)).status == "pending"
    assert bot.calls == []

    bot.errors.clear()
    await scheduler.process_due(NOW + timedelta(seconds=5))
    assert bot.calls == []  # пауза между попытками
    await scheduler.process_due(NOW + timedelta(minutes=2))
    assert (await greetings_repo.get(gid)).status == "sent"


async def test_text_failure_after_photos_is_not_retried(
    scheduler, bot, add, greetings_repo
):
    gid = await add(text="я" * 2000)
    bot.errors["message", PLAYER] = TelegramNetworkError(method=None, message="down")
    await scheduler.process_due(NOW)
    g = await greetings_repo.get(gid)
    assert g.status == "failed"
    assert len(bot.to(PLAYER)) == 1


async def test_bad_request_error_is_escaped_in_report(scheduler, bot, add):
    await add()
    bot.errors["album", PLAYER] = TelegramBadRequest(method=None, message="bad <b> tag")
    await scheduler.process_due(NOW)
    assert "bad &lt;b&gt; tag" in bot.to(ADMIN)[0][2]


async def test_too_late_is_not_sent(scheduler, bot, add, greetings_repo):
    gid = await add()
    await scheduler.process_due(NOW + timedelta(hours=25))
    assert bot.to(PLAYER) == []
    assert (await greetings_repo.get(gid)).status == "failed"


async def test_interrupted_send_is_reported_not_repeated(
    scheduler, bot, add, greetings_repo
):
    gid = await add()
    await greetings_repo.claim(gid)
    await scheduler.recover()
    await scheduler.process_due(NOW)
    assert bot.to(PLAYER) == []
    assert (await greetings_repo.get(gid)).status == "failed"


async def test_run_sends_and_stops(scheduler, bot, add):
    import asyncio

    await add(send_at=datetime.now(UTC))
    task = asyncio.create_task(scheduler.run())
    async with asyncio.timeout(3):
        while len(bot.calls) < 2:
            await asyncio.sleep(0.01)
        scheduler.stop()
        await task


async def test_search_ignores_case_for_cyrillic(users_repo):
    await users_repo.upsert(PLAYER, None, "Иван")
    assert [u.user_id for u in await users_repo.search("иВАН")] == [PLAYER]
