from __future__ import annotations

import asyncio
import itertools
from zoneinfo import ZoneInfo

import aiohttp
import pytest
import pytest_asyncio
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.base import BaseSession
from aiogram.enums import ParseMode
from aiogram.methods import EditMessageText, SendMessage
from aiogram.types import Update

from bot import db
from bot.config import Config
from bot.handlers import register_all
from bot.middlewares.ban_check import BanCheckMiddleware
from bot.middlewares.deps import DepsMiddleware
from bot.repositories import (
    GreetingsRepo,
    InquiryRecipientsRepo,
    MenuButtonsRepo,
    OrganizersRepo,
    RegulationRepo,
    SubscriptionsRepo,
    TournamentsRepo,
    UsersRepo,
)
from bot.services.regulation import RegulationService

ADMIN, IVAN, OLGA = 1, 2, 3


@pytest_asyncio.fixture
async def conn():
    c = await db.connect(":memory:")
    try:
        yield c
    finally:
        await c.close()


@pytest_asyncio.fixture
async def users_repo(conn):
    return UsersRepo(conn)


@pytest_asyncio.fixture
async def tournaments_repo(conn):
    return TournamentsRepo(conn)


@pytest_asyncio.fixture
async def subscriptions_repo(conn):
    return SubscriptionsRepo(conn)


@pytest_asyncio.fixture
async def inquiry_recipients_repo(conn):
    return InquiryRecipientsRepo(conn)


@pytest_asyncio.fixture
async def organizers_repo(conn):
    return OrganizersRepo(conn)


@pytest_asyncio.fixture
async def menu_buttons_repo(conn):
    return MenuButtonsRepo(conn)


@pytest_asyncio.fixture
async def greetings_repo(conn):
    return GreetingsRepo(conn)


@pytest_asyncio.fixture
async def regulation_repo(conn):
    return RegulationRepo(conn)


@pytest.fixture
def config():
    return Config(
        bot_token="1:a",
        admin_ids=frozenset({ADMIN}),
        db_path=":memory:",
        log_level="INFO",
        timezone=ZoneInfo("Europe/Moscow"),
        google_doc_id="doc",
        opencode_api_key="test-key",
    )


@pytest_asyncio.fixture
async def regulation(regulation_repo, config):
    async with aiohttp.ClientSession() as http:
        yield RegulationService(regulation_repo, http, config)


# ---------- диалоги: реальный Dispatcher, подставная сессия Telegram ----------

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


@pytest.fixture(scope="session")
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
    users_repo,
    tournaments_repo,
    subscriptions_repo,
    inquiry_recipients_repo,
    organizers_repo,
    menu_buttons_repo,
    greetings_repo,
    config,
    regulation,
):
    deps = DepsMiddleware(
        config=config,
        users_repo=users_repo,
        tournaments_repo=tournaments_repo,
        subscriptions_repo=subscriptions_repo,
        inquiry_recipients_repo=inquiry_recipients_repo,
        organizers_repo=organizers_repo,
        menu_buttons_repo=menu_buttons_repo,
        greetings_repo=greetings_repo,
        regulation=regulation,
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
