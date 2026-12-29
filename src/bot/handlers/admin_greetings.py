"""Адресные поздравления: админ готовит сообщение, бот отправляет его в срок."""
from __future__ import annotations

import asyncio
import html
import math
from datetime import UTC, datetime
from urllib.parse import urlsplit

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot import texts
from bot.config import Config
from bot.keyboards import greetings as kb
from bot.keyboards.callbacks import AdminCB, GreetingCB
from bot.middlewares.admin_only import AdminOnlyMiddleware
from bot.repositories import Greeting, GreetingsRepo, UsersRepo
from bot.services import greetings as service
from bot.states import NewGreeting

router = Router(name="admin_greetings")
router.message.middleware(AdminOnlyMiddleware())
router.callback_query.middleware(AdminOnlyMiddleware())
# Команды (/admin и т.п.) посреди мастера должны работать, а не стать текстом.
router.message.filter(~F.text.startswith("/"))

PAGE_SIZE = 10
# Картинки альбома приходят отдельными сообщениями почти одновременно.
ALBUM_SETTLE_SEC = 1.0


def _is_valid_url(value: str) -> bool:
    if any(c.isspace() for c in value):
        return False
    try:
        parts = urlsplit(value)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and "." in parts.netloc


async def _name(users_repo: UsersRepo, user_id: int) -> str:
    return html.escape(service.display_name(await users_repo.get(user_id), user_id))


# ---------- список и карточка ----------

@router.callback_query(AdminCB.filter(F.action == "greetings"))
@router.callback_query(GreetingCB.filter(F.action == "list"))
async def cb_list(
    callback: CallbackQuery,
    state: FSMContext,
    greetings_repo: GreetingsRepo,
    users_repo: UsersRepo,
    config: Config,
    callback_data: AdminCB | GreetingCB,
) -> None:
    await state.clear()
    page = callback_data.page if isinstance(callback_data, GreetingCB) else 0
    await _show_list(callback, greetings_repo, users_repo, config, page)
    await callback.answer()


async def _show_list(
    callback: CallbackQuery,
    greetings_repo: GreetingsRepo,
    users_repo: UsersRepo,
    config: Config,
    page: int = 0,
) -> None:
    total = await greetings_repo.count_pending()
    pages = max(1, math.ceil(total / PAGE_SIZE))
    page = max(0, min(page, pages - 1))
    greetings = await greetings_repo.list_pending(page * PAGE_SIZE, PAGE_SIZE)
    items = [(g, await users_repo.get(g.user_id)) for g in greetings]
    text = (
        texts.GREETINGS_LIST_HEADER.format(n=total)
        if total
        else texts.GREETINGS_LIST_EMPTY
    )
    await callback.message.edit_text(
        text,
        reply_markup=kb.greetings_list(items, page=page, pages=pages, tz=config.timezone),
    )


async def _get_pending(
    callback: CallbackQuery, greetings_repo: GreetingsRepo, greeting_id: int
) -> Greeting | None:
    g = await greetings_repo.get(greeting_id)
    if g is None or g.status != "pending":
        await callback.answer(texts.GREETING_NOT_PENDING, show_alert=True)
        return None
    return g


@router.callback_query(GreetingCB.filter(F.action == "view"))
async def cb_view(
    callback: CallbackQuery,
    callback_data: GreetingCB,
    greetings_repo: GreetingsRepo,
    users_repo: UsersRepo,
    config: Config,
) -> None:
    g = await _get_pending(callback, greetings_repo, callback_data.id)
    if g is None:
        return
    await callback.message.edit_text(
        texts.GREETING_CARD.format(
            id=g.id,
            name=await _name(users_repo, g.user_id),
            when=service.format_send_at(g.send_at, config.timezone),
        ),
        reply_markup=kb.greeting_card(g.id),
    )
    await callback.answer()


@router.callback_query(GreetingCB.filter(F.action == "show"))
async def cb_show(
    callback: CallbackQuery,
    callback_data: GreetingCB,
    greetings_repo: GreetingsRepo,
    bot: Bot,
) -> None:
    g = await _get_pending(callback, greetings_repo, callback_data.id)
    if g is None:
        return
    await callback.answer()
    await service.deliver(
        bot, callback.from_user.id, text=g.text, photos=g.photos, link=g.link
    )


@router.callback_query(GreetingCB.filter(F.action == "del"))
async def cb_delete(
    callback: CallbackQuery,
    callback_data: GreetingCB,
    greetings_repo: GreetingsRepo,
    users_repo: UsersRepo,
    config: Config,
) -> None:
    g = await _get_pending(callback, greetings_repo, callback_data.id)
    if g is None:
        return
    await callback.message.edit_text(
        texts.GREETING_CANCEL_CONFIRM.format(
            name=await _name(users_repo, g.user_id),
            when=service.format_send_at(g.send_at, config.timezone),
        ),
        reply_markup=kb.delete_confirm(g.id),
    )
    await callback.answer()


@router.callback_query(GreetingCB.filter(F.action == "del_yes"))
async def cb_delete_confirmed(
    callback: CallbackQuery,
    callback_data: GreetingCB,
    greetings_repo: GreetingsRepo,
    users_repo: UsersRepo,
    config: Config,
) -> None:
    cancelled = await greetings_repo.cancel(callback_data.id)
    await callback.answer(
        texts.GREETING_CANCELLED if cancelled else texts.GREETING_NOT_PENDING,
        show_alert=not cancelled,
    )
    await _show_list(callback, greetings_repo, users_repo, config)


# ---------- мастер: получатель ----------

@router.callback_query(GreetingCB.filter(F.action == "new"))
async def cb_new(
    callback: CallbackQuery, state: FSMContext, users_repo: UsersRepo
) -> None:
    await state.clear()
    await state.set_state(NewGreeting.waiting_for_recipient)
    await _show_recipients(callback, users_repo)


@router.callback_query(GreetingCB.filter(F.action == "again"))
async def cb_again(
    callback: CallbackQuery,
    callback_data: GreetingCB,
    state: FSMContext,
    greetings_repo: GreetingsRepo,
    users_repo: UsersRepo,
) -> None:
    """Те же картинки, текст, ссылка и время — но другому человеку."""
    g = await greetings_repo.get(callback_data.id)
    if g is None:
        await callback.answer(texts.GREETING_BUTTON_STALE, show_alert=True)
        return
    await state.clear()
    await state.update_data(
        photos=[[i, file_id] for i, file_id in enumerate(g.photos)],
        photos_done=True,
        text=g.text,
        link=g.link,
        send_at=g.send_at.isoformat(),
    )
    await state.set_state(NewGreeting.waiting_for_recipient)
    await _show_recipients(callback, users_repo)


@router.callback_query(
    NewGreeting.waiting_for_recipient, GreetingCB.filter(F.action == "page")
)
async def cb_recipients_page(
    callback: CallbackQuery, callback_data: GreetingCB, users_repo: UsersRepo
) -> None:
    await _show_recipients(callback, users_repo, callback_data.page)


async def _show_recipients(
    callback: CallbackQuery, users_repo: UsersRepo, page: int = 0
) -> None:
    total = await users_repo.count()
    pages = max(1, math.ceil(total / PAGE_SIZE))
    page = max(0, min(page, pages - 1))
    users = await users_repo.list_page(offset=page * PAGE_SIZE, limit=PAGE_SIZE)
    text = (
        texts.GREETING_PICK_RECIPIENT.format(total=total, page=page + 1, pages=pages)
        if total
        else texts.GREETING_PICK_EMPTY
    )
    await callback.message.edit_text(
        text, reply_markup=kb.pick_recipient(users, page=page, pages=pages)
    )
    await callback.answer()


@router.message(NewGreeting.waiting_for_recipient)
async def msg_search_recipient(message: Message, users_repo: UsersRepo) -> None:
    query = (message.text or "").strip().removeprefix("@")
    users = await users_repo.search(query)
    text = (
        texts.GREETING_SEARCH_RESULTS.format(n=len(users))
        if users
        else texts.GREETING_SEARCH_EMPTY.format(q=html.escape(query))
    )
    await message.answer(text, reply_markup=kb.pick_recipient(users))


@router.callback_query(GreetingCB.filter(F.action == "pick"))
async def cb_pick_recipient(
    callback: CallbackQuery,
    callback_data: GreetingCB,
    state: FSMContext,
    users_repo: UsersRepo,
    config: Config,
    bot: Bot,
) -> None:
    """Вызывается и из мастера, и с карточки игрока (тогда мастер начинается здесь)."""
    user = await users_repo.get(callback_data.user_id)
    if user is None:
        await callback.answer(texts.GREETING_BUTTON_STALE, show_alert=True)
        return
    if user.is_banned:
        await callback.answer(texts.GREETING_RECIPIENT_BANNED, show_alert=True)
        return
    if await state.get_state() != NewGreeting.waiting_for_recipient.state:
        await state.clear()
    await state.update_data(user_id=user.user_id)
    await callback.answer()
    await _next_step(callback.message, state, users_repo, config, bot)


# ---------- мастер: переход к следующему незаполненному шагу ----------

async def _next_step(
    message: Message,
    state: FSMContext,
    users_repo: UsersRepo,
    config: Config,
    bot: Bot,
) -> None:
    data = await state.get_data()
    if not data.get("photos_done"):
        await state.set_state(NewGreeting.waiting_for_photos)
        await message.answer(
            texts.GREETING_ENTER_PHOTOS.format(
                name=await _name(users_repo, data["user_id"])
            ),
            reply_markup=kb.step(texts.BTN_GREETING_NO_PHOTOS, "photos_done"),
        )
    elif "text" not in data:
        await state.set_state(NewGreeting.waiting_for_text)
        await message.answer(texts.GREETING_ENTER_TEXT, reply_markup=kb.step())
    elif "link" not in data:
        await state.set_state(NewGreeting.waiting_for_link)
        await message.answer(
            texts.GREETING_ENTER_LINK,
            reply_markup=kb.step(texts.BTN_GREETING_NO_LINK, "no_link"),
        )
    elif _send_at(data) <= datetime.now(UTC):
        await state.set_state(NewGreeting.waiting_for_date)
        now = datetime.now(config.timezone)
        await message.answer(
            texts.GREETING_ENTER_DATE.format(
                tz=config.timezone, now=f"{now:%d.%m.%Y %H:%M}"
            ),
            reply_markup=kb.step(),
        )
    else:
        await _show_preview(message, state, users_repo, config, bot)


def _send_at(data: dict) -> datetime:
    raw = data.get("send_at")
    return datetime.fromisoformat(raw) if raw else datetime.min.replace(tzinfo=UTC)


def _photo_ids(data: dict) -> list[str]:
    return [file_id for _, file_id in data.get("photos", [])]


async def _show_preview(
    message: Message,
    state: FSMContext,
    users_repo: UsersRepo,
    config: Config,
    bot: Bot,
) -> None:
    data = await state.get_data()
    try:
        await service.deliver(
            bot,
            message.chat.id,
            text=data["text"],
            photos=_photo_ids(data),
            link=data["link"],
        )
    except (TelegramAPIError, service.PartialDeliveryError) as e:
        await state.clear()
        await message.answer(
            texts.GREETING_PREVIEW_FAILED.format(error=html.escape(str(e)))
        )
        return
    user = await users_repo.get(data["user_id"])
    blocked = user is not None and user.is_blocked
    await state.set_state(NewGreeting.waiting_for_confirm)
    await message.answer(
        texts.GREETING_CONFIRM.format(
            name=await _name(users_repo, data["user_id"]),
            when=service.format_send_at(_send_at(data), config.timezone),
            warning=texts.GREETING_WARN_BLOCKED if blocked else "",
        ),
        reply_markup=kb.step(texts.BTN_GREETING_SAVE, "save"),
    )


# ---------- мастер: картинки ----------

@router.message(NewGreeting.waiting_for_photos, F.photo)
async def msg_photo(
    message: Message,
    state: FSMContext,
    users_repo: UsersRepo,
    config: Config,
    bot: Bot,
) -> None:
    # Сообщения альбома обрабатываются параллельно, поэтому между чтением и записью
    # состояния не должно быть сетевых вызовов, а порядок берём по message_id.
    data = await state.get_data()
    photos = sorted(
        [*data.get("photos", []), [message.message_id, message.photo[-1].file_id]]
    )[: service.MAX_PHOTOS]
    update: dict = {"photos": photos}
    if message.caption and "text" not in data:
        update["text"] = message.html_text
    await state.update_data(update)

    if message.media_group_id:
        # Ждём остальные части альбома и отвечаем один раз — на последнюю из них.
        await asyncio.sleep(ALBUM_SETTLE_SEC)
        if await state.get_state() != NewGreeting.waiting_for_photos.state:
            return
        photos = (await state.get_data())["photos"]
        if photos[-1][0] != message.message_id:
            return

    if len(photos) < service.MAX_PHOTOS:
        await message.answer(
            texts.GREETING_PHOTO_ONE,
            reply_markup=kb.step(texts.BTN_GREETING_NEXT, "photos_done"),
        )
        return
    await state.update_data(photos_done=True)
    await _next_step(message, state, users_repo, config, bot)


@router.message(NewGreeting.waiting_for_photos)
async def msg_photo_expected(message: Message, state: FSMContext) -> None:
    has_photo = bool((await state.get_data()).get("photos"))
    await message.answer(
        texts.GREETING_PHOTO_EXPECTED,
        reply_markup=kb.step(
            texts.BTN_GREETING_NEXT if has_photo else texts.BTN_GREETING_NO_PHOTOS,
            "photos_done",
        ),
    )


@router.callback_query(
    NewGreeting.waiting_for_photos, GreetingCB.filter(F.action == "photos_done")
)
async def cb_photos_done(
    callback: CallbackQuery,
    state: FSMContext,
    users_repo: UsersRepo,
    config: Config,
    bot: Bot,
) -> None:
    await state.update_data(photos_done=True)
    await callback.answer()
    await _next_step(callback.message, state, users_repo, config, bot)


# ---------- мастер: текст, ссылка, дата ----------

@router.message(NewGreeting.waiting_for_text)
async def msg_text(
    message: Message,
    state: FSMContext,
    users_repo: UsersRepo,
    config: Config,
    bot: Bot,
) -> None:
    if not (message.text or "").strip():
        await message.answer(texts.GREETING_TEXT_EXPECTED, reply_markup=kb.step())
        return
    await state.update_data(text=message.html_text)
    await _next_step(message, state, users_repo, config, bot)


@router.message(NewGreeting.waiting_for_link)
async def msg_link(
    message: Message,
    state: FSMContext,
    users_repo: UsersRepo,
    config: Config,
    bot: Bot,
) -> None:
    no_link = kb.step(texts.BTN_GREETING_NO_LINK, "no_link")
    link = (message.text or "").strip()
    if not _is_valid_url(link):
        await message.answer(texts.GREETING_LINK_INVALID, reply_markup=no_link)
        return
    data = await state.get_data()
    length = service.visible_length(service.build_html(data["text"], link))
    if length > service.TEXT_LIMIT:
        await message.answer(
            texts.GREETING_TOO_LONG.format(length=length, limit=service.TEXT_LIMIT),
            reply_markup=no_link,
        )
        return
    await state.update_data(link=link)
    await _next_step(message, state, users_repo, config, bot)


@router.callback_query(
    NewGreeting.waiting_for_link, GreetingCB.filter(F.action == "no_link")
)
async def cb_no_link(
    callback: CallbackQuery,
    state: FSMContext,
    users_repo: UsersRepo,
    config: Config,
    bot: Bot,
) -> None:
    await state.update_data(link=None)
    await callback.answer()
    await _next_step(callback.message, state, users_repo, config, bot)


@router.message(NewGreeting.waiting_for_date)
async def msg_date(
    message: Message,
    state: FSMContext,
    users_repo: UsersRepo,
    config: Config,
    bot: Bot,
) -> None:
    now = datetime.now(UTC)
    send_at = service.parse_send_at(message.text or "", config.timezone, now)
    if send_at is None:
        await message.answer(texts.GREETING_DATE_INVALID, reply_markup=kb.step())
        return
    if send_at <= now:
        await message.answer(texts.GREETING_DATE_PAST, reply_markup=kb.step())
        return
    await state.update_data(send_at=send_at.isoformat())
    await _next_step(message, state, users_repo, config, bot)


# ---------- мастер: подтверждение и отмена ----------

@router.callback_query(
    NewGreeting.waiting_for_confirm, GreetingCB.filter(F.action == "save")
)
async def cb_save(
    callback: CallbackQuery,
    state: FSMContext,
    greetings_repo: GreetingsRepo,
    users_repo: UsersRepo,
    config: Config,
    bot: Bot,
) -> None:
    data = await state.get_data()
    send_at = _send_at(data)
    if send_at <= datetime.now(UTC):
        await callback.answer(texts.GREETING_DATE_PAST, show_alert=True)
        await _next_step(callback.message, state, users_repo, config, bot)
        return
    await state.clear()
    greeting_id = await greetings_repo.create(
        user_id=data["user_id"],
        created_by=callback.from_user.id,
        text=data["text"],
        photos=_photo_ids(data),
        link=data["link"],
        send_at=send_at,
    )
    await callback.message.edit_text(
        texts.GREETING_SAVED.format(
            name=await _name(users_repo, data["user_id"]),
            when=service.format_send_at(send_at, config.timezone),
        ),
        reply_markup=kb.saved(greeting_id),
    )
    await callback.answer()


@router.callback_query(GreetingCB.filter(F.action == "cancel"))
async def cb_cancel(
    callback: CallbackQuery,
    state: FSMContext,
    greetings_repo: GreetingsRepo,
    users_repo: UsersRepo,
    config: Config,
) -> None:
    await state.clear()
    await _show_list(callback, greetings_repo, users_repo, config)
    await callback.answer(texts.CANCELLED)


@router.callback_query(GreetingCB.filter())
async def cb_stale(callback: CallbackQuery) -> None:
    """Кнопка от уже пройденного шага мастера."""
    await callback.answer(texts.GREETING_BUTTON_STALE, show_alert=True)
