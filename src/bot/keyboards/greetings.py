from datetime import tzinfo

from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot import texts
from bot.keyboards.callbacks import GreetingCB, MenuCB
from bot.repositories import Greeting, User
from bot.services.greetings import display_name


def _nav(kb: InlineKeyboardBuilder, action: str, page: int, pages: int) -> None:
    nav = InlineKeyboardBuilder()
    if page > 0:
        nav.button(
            text=texts.BTN_PREV_PAGE,
            callback_data=GreetingCB(action=action, page=page - 1),
        )
    if page < pages - 1:
        nav.button(
            text=texts.BTN_NEXT_PAGE,
            callback_data=GreetingCB(action=action, page=page + 1),
        )
    nav.adjust(2)
    kb.attach(nav)


def _single(text: str, callback_data: GreetingCB | MenuCB) -> InlineKeyboardBuilder:
    kb = InlineKeyboardBuilder()
    kb.button(text=text, callback_data=callback_data)
    return kb


def greetings_list(
    items: list[tuple[Greeting, User | None]], *, page: int, pages: int, tz: tzinfo
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for g, user in items:
        kb.button(
            text=f"{g.send_at.astimezone(tz):%d.%m.%y %H:%M} · "
            f"{display_name(user, g.user_id)}",
            callback_data=GreetingCB(action="view", id=g.id),
        )
    kb.adjust(1)
    _nav(kb, "list", page, pages)
    kb.attach(_single(texts.BTN_GREETING_NEW, GreetingCB(action="new")))
    kb.attach(_single(texts.BACK, MenuCB(action="admin")))
    return kb.as_markup()


def greeting_card(greeting_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(
        text=texts.BTN_GREETING_SHOW, callback_data=GreetingCB(action="show", id=greeting_id)
    )
    kb.button(
        text=texts.BTN_GREETING_AGAIN,
        callback_data=GreetingCB(action="again", id=greeting_id),
    )
    kb.button(
        text=texts.BTN_GREETING_DELETE,
        callback_data=GreetingCB(action="del", id=greeting_id),
    )
    kb.button(text=texts.BACK, callback_data=GreetingCB(action="list"))
    kb.adjust(1)
    return kb.as_markup()


def delete_confirm(greeting_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(
        text=texts.BTN_YES, callback_data=GreetingCB(action="del_yes", id=greeting_id)
    )
    kb.button(text=texts.BTN_NO, callback_data=GreetingCB(action="view", id=greeting_id))
    return kb.as_markup()


def pick_recipient(
    users: list[User], *, page: int = 0, pages: int = 1
) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for u in users:
        marker = " 🚫" if u.is_banned else " ⚪" if u.is_blocked else ""
        kb.button(
            text=f"{display_name(u, u.user_id)}{marker}",
            callback_data=GreetingCB(action="pick", user_id=u.user_id),
        )
    kb.adjust(1)
    _nav(kb, "page", page, pages)
    kb.attach(_single(texts.CANCEL, GreetingCB(action="cancel")))
    return kb.as_markup()


def step(text: str | None = None, action: str = "") -> InlineKeyboardMarkup:
    """Клавиатура шага мастера: необязательная кнопка действия и отмена."""
    kb = InlineKeyboardBuilder()
    if text:
        kb.button(text=text, callback_data=GreetingCB(action=action))
    kb.button(text=texts.CANCEL, callback_data=GreetingCB(action="cancel"))
    kb.adjust(1)
    return kb.as_markup()


def saved(greeting_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(
        text=texts.BTN_GREETING_AGAIN,
        callback_data=GreetingCB(action="again", id=greeting_id),
    )
    kb.button(text=texts.BTN_ADMIN_GREETINGS, callback_data=GreetingCB(action="list"))
    kb.adjust(1)
    return kb.as_markup()
