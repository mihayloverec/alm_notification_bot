"""Мастер поздравлений целиком: реальный Dispatcher, подставная сессия Telegram."""
from __future__ import annotations

import asyncio
import itertools
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.enums import ParseMode
from aiogram.methods import EditMessageText, SendMediaGroup, SendMessage
from aiogram.types import Update

from bot import texts
from bot.config import Config
from bot.handlers import admin_greetings, register_all
from bot.keyboards.callbacks import AdminCB, GreetingCB
from bot.middlewares.ban_check import BanCheckMiddleware
from bot.middlewares.deps import DepsMiddleware

ADMIN, IVAN, OLGA = 1, 2, 3


class FakeSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.sent: list = []

    async def make_request(self, bot, method, timeout=None):
        await asyncio.sleep(0)
        self.sent.append(method)
        return True

    async def close(self) -> None: ...

    async def stream_content(self, *args, **kwargs):
        yield b""


@pytest.fixture(scope="module")
def dispatcher():
    # Роутеры — модульные синглтоны, к диспетчеру их можно подключить один раз.
    dp = Dispatcher()
    register_all(dp)
    return dp


class Client:
    def __init__(self, dp: Dispatcher, bot: Bot, session: FakeSession) -> None:
        self.dp, self.bot, self.session = dp, bot, session
        self._ids = itertools.count(100)

    async def _feed(self, user_id: int, **payload) -> None:
        update = {"update_id": next(self._ids), **payload}
        await self.dp.feed_update(
            self.bot, Update.model_validate(update, context={"bot": self.bot})
        )

    def _message(self, user_id: int, message_id: int | None = None, **content) -> dict:
        return {
            "message_id": message_id or next(self._ids),
            "date": 1_700_000_000,
            "chat": {"id": user_id, "type": "private"},
            "from": {"id": user_id, "is_bot": False, "first_name": "U"},
            **content,
        }

    async def message(self, user_id: int = ADMIN, **content) -> None:
        await self._feed(user_id, message=self._message(user_id, **content))

    async def photo(self, file_id: str, **content) -> None:
        size = {"file_id": file_id, "file_unique_id": file_id, "width": 1, "height": 1}
        await self.message(photo=[size], **content)

    async def click(self, data, user_id: int = ADMIN) -> None:
        await self._feed(
            user_id,
            callback_query={
                "id": "1",
                "from": {"id": user_id, "is_bot": False, "first_name": "U"},
                "chat_instance": "1",
                "data": data.pack(),
                "message": self._message(user_id, text="x"),
            },
        )

    def texts(self) -> list[str]:
        return [
            m.text for m in self.session.sent if isinstance(m, SendMessage | EditMessageText)
        ]


@pytest.fixture
async def client(
    dispatcher,
    monkeypatch,
    users_repo,
    tournaments_repo,
    subscriptions_repo,
    inquiry_recipients_repo,
    organizers_repo,
    menu_buttons_repo,
    greetings_repo,
):
    monkeypatch.setattr(admin_greetings, "ALBUM_SETTLE_SEC", 0.05)
    config = Config(
        bot_token="1:a",
        admin_ids=frozenset({ADMIN}),
        db_path=":memory:",
        log_level="INFO",
        timezone=ZoneInfo("Europe/Moscow"),
    )
    deps = DepsMiddleware(
        config=config,
        users_repo=users_repo,
        tournaments_repo=tournaments_repo,
        subscriptions_repo=subscriptions_repo,
        inquiry_recipients_repo=inquiry_recipients_repo,
        organizers_repo=organizers_repo,
        menu_buttons_repo=menu_buttons_repo,
        greetings_repo=greetings_repo,
    )
    ban_check = BanCheckMiddleware()
    observers = (dispatcher.message, dispatcher.callback_query)
    for observer in observers:
        observer.middleware(deps)
        observer.middleware(ban_check)
    await users_repo.upsert(IVAN, "ivan", "Иван")
    await users_repo.upsert(OLGA, None, "Ольга")
    session = FakeSession()
    bot = Bot("1:a", session=session, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    yield Client(dispatcher, bot, session)
    for observer in observers:
        observer.middleware.unregister(deps)
        observer.middleware.unregister(ban_check)
    dispatcher.fsm.storage.storage.clear()


BOLD = [{"type": "bold", "offset": 0, "length": 7}]


async def test_album_wizard_then_same_for_another(client, greetings_repo):
    await client.click(AdminCB(action="greetings"))
    await client.click(GreetingCB(action="new"))
    await client.message(text="иван")
    assert client.texts()[-1] == texts.GREETING_SEARCH_RESULTS.format(n=1)
    await client.click(GreetingCB(action="pick", user_id=IVAN))

    # Альбом: части обрабатываются параллельно и приходят не по порядку
    await asyncio.gather(
        client.photo("B", message_id=5002, media_group_id="g"),
        client.photo(
            "A", message_id=5001, media_group_id="g",
            caption="С Новым годом", caption_entities=BOLD,
        ),
    )
    assert client.texts()[-1] == texts.GREETING_ENTER_LINK  # один ответ, текст взят
    assert texts.GREETING_PHOTO_ONE not in client.texts()

    await client.message(text="не ссылка")
    assert client.texts()[-1] == texts.GREETING_LINK_INVALID
    await client.message(text="https://example.com/gift")
    await client.message(text="31.12.2020 23:59")
    assert client.texts()[-1] == texts.GREETING_DATE_PAST
    await client.message(text="31.12.2090 23:59")

    [preview] = [m for m in client.session.sent if isinstance(m, SendMediaGroup)]
    assert preview.chat_id == ADMIN
    assert [m.media for m in preview.media] == ["A", "B"]
    assert preview.media[0].caption.startswith("<b>С Новым</b> годом")
    assert await greetings_repo.count_pending() == 0  # без подтверждения не сохраняем

    await client.click(GreetingCB(action="save"))
    [g] = await greetings_repo.list_pending(0, 10)
    assert (g.user_id, g.created_by, g.photos) == (IVAN, ADMIN, ["A", "B"])
    assert g.link == "https://example.com/gift"
    assert g.send_at == datetime(2090, 12, 31, 20, 59, tzinfo=UTC)

    # «Такое же другому»: только выбор человека, дальше сразу превью
    await client.click(GreetingCB(action="again", id=g.id))
    await client.click(GreetingCB(action="pick", user_id=OLGA))
    await client.click(GreetingCB(action="save"))
    first, second = await greetings_repo.list_pending(0, 10)
    assert second.user_id == OLGA
    assert (second.text, second.photos, second.link, second.send_at) == (
        first.text, first.photos, first.link, first.send_at,
    )

    for action in ("list", "view", "show", "del", "del_yes"):
        await client.click(GreetingCB(action=action, id=second.id))
    assert await greetings_repo.count_pending() == 1


async def test_from_player_card_single_photo_no_link(client, greetings_repo):
    await client.click(GreetingCB(action="pick", user_id=IVAN))
    await client.photo("A")
    assert client.texts()[-1] == texts.GREETING_PHOTO_ONE
    await client.click(GreetingCB(action="photos_done"))
    await client.message(text="Поздравляем", entities=[{**BOLD[0], "length": 11}])
    await client.click(GreetingCB(action="no_link"))
    await client.message(text="01.03 10:00")
    await client.click(GreetingCB(action="save"))
    [g] = await greetings_repo.list_pending(0, 10)
    assert (g.photos, g.text, g.link) == (["A"], "<b>Поздравляем</b>", None)


async def test_command_leaves_wizard(client, greetings_repo):
    await client.click(GreetingCB(action="pick", user_id=IVAN))
    await client.click(GreetingCB(action="photos_done"))
    await client.message(text="/admin")
    assert client.texts()[-1] == texts.ADMIN_MENU
    await client.click(GreetingCB(action="save"))  # старая кнопка ничего не делает
    assert await greetings_repo.count_pending() == 0


async def test_not_available_to_non_admins(client, organizers_repo, greetings_repo):
    await organizers_repo.add(OLGA)
    for user_id in (IVAN, OLGA):
        await client.click(GreetingCB(action="new"), user_id=user_id)
        await client.click(GreetingCB(action="pick", user_id=IVAN), user_id=user_id)
    assert client.texts() == []
