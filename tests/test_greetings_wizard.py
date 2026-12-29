"""Мастер поздравлений целиком: реальный Dispatcher, подставная сессия Telegram."""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from aiogram.methods import SendMediaGroup

from bot import texts
from bot.handlers import admin_greetings
from bot.keyboards.callbacks import AdminCB, GreetingCB

from .conftest import ADMIN, IVAN, OLGA


@pytest.fixture(autouse=True)
def fast_albums(monkeypatch):
    monkeypatch.setattr(admin_greetings, "ALBUM_SETTLE_SEC", 0.05)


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
