from __future__ import annotations

import asyncio
import html
import logging
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta, tzinfo

from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError,
)
from aiogram.types import InputMediaPhoto

from bot import texts
from bot.repositories import Greeting, GreetingsRepo, User, UsersRepo
from bot.services.broadcast import CAPTION_LIMIT, tg_length

log = logging.getLogger(__name__)

MAX_PHOTOS = 2
TEXT_LIMIT = 4096

POLL_INTERVAL_SEC = 15
# Если бот лежал дольше — поздравление уже неуместно, пусть решает админ.
MAX_LATENESS = timedelta(hours=24)
_RETRY_BASE_SEC = 30
_RETRY_MAX_SEC = 1800
_FLOOD_RETRIES = 3

_DATE_RE = re.compile(
    r"^(\d{1,2})\.(\d{1,2})(?:\.(\d{4}))?\s+(\d{1,2}):(\d{2})$"
)


class PartialDeliveryError(Exception):
    """Картинки дошли, а текст нет: повтор с начала продублировал бы картинки."""


# ---------- дата ----------

def parse_send_at(raw: str, tz: tzinfo, now: datetime) -> datetime | None:
    """Разобрать «ДД.ММ[.ГГГГ] ЧЧ:ММ» в поясе tz. Без года — ближайшая будущая дата.

    None — не распознано. Дата с явным годом может оказаться в прошлом,
    это проверяет вызывающий код.
    """
    match = _DATE_RE.match(raw.strip())
    if match is None:
        return None
    day, month, year, hour, minute = (int(g) if g else None for g in match.groups())
    local_year = now.astimezone(tz).year
    # 8 лет вперёд — максимальный промежуток между двумя 29 февраля
    years = [year] if year else range(local_year, local_year + 9)
    for candidate_year in years:
        try:
            value = datetime(candidate_year, month, day, hour, minute, tzinfo=tz)
        except ValueError:
            continue
        if year or value > now:
            return value
    return None


def format_send_at(value: datetime, tz: tzinfo) -> str:
    return f"{value.astimezone(tz):%d.%m.%Y %H:%M} ({tz})"


# ---------- содержимое ----------

def build_html(text: str, link: str | None) -> str:
    if not link:
        return text
    safe = html.escape(link)
    return f'{text}\n\n🔗 <a href="{safe}">{safe}</a>'


def visible_length(html_text: str) -> int:
    """Длина после разбора разметки — лимиты Telegram считаются по ней."""
    return tg_length(html.unescape(re.sub(r"<[^>]+>", "", html_text)))


async def deliver(
    bot: Bot, chat_id: int, *, text: str, photos: list[str], link: str | None
) -> None:
    """Отправить поздравление. Используется и для превью, и для реальной отправки."""
    body = build_html(text, link)
    if not photos:
        await _call(
            lambda: bot.send_message(chat_id, body, parse_mode=ParseMode.HTML)
        )
        return

    # Подпись к картинкам короче обычного сообщения: длинный текст шлём следом.
    fits_caption = visible_length(body) <= CAPTION_LIMIT
    caption = body if fits_caption else None

    if len(photos) == 1:
        await _call(
            lambda: bot.send_photo(
                chat_id, photos[0], caption=caption, parse_mode=ParseMode.HTML
            )
        )
    else:
        media = [InputMediaPhoto(media=file_id) for file_id in photos]
        media[0] = InputMediaPhoto(
            media=photos[0], caption=caption, parse_mode=ParseMode.HTML
        )
        await _call(lambda: bot.send_media_group(chat_id, media))

    if not fits_caption:
        try:
            await _call(
                lambda: bot.send_message(chat_id, body, parse_mode=ParseMode.HTML)
            )
        except TelegramAPIError as e:
            raise PartialDeliveryError(str(e)) from e


async def _call(send: Callable[[], Awaitable[object]]) -> None:
    for attempt in range(_FLOOD_RETRIES):
        try:
            await send()
            return
        except TelegramRetryAfter as e:
            if attempt == _FLOOD_RETRIES - 1:
                raise
            log.warning("greeting: retry after %s sec", e.retry_after)
            await asyncio.sleep(e.retry_after)


def display_name(user: User | None, user_id: int) -> str:
    """Имя получателя в виде обычного текста (без экранирования)."""
    if user is None:
        return f"id:{user_id}"
    if user.first_name and user.username:
        return f"{user.first_name} (@{user.username})"
    return user.first_name or (f"@{user.username}" if user.username else f"id:{user_id}")


# ---------- планировщик ----------

class GreetingScheduler:
    def __init__(
        self, bot: Bot, greetings_repo: GreetingsRepo, users_repo: UsersRepo
    ) -> None:
        self._bot = bot
        self._greetings = greetings_repo
        self._users = users_repo
        self._stop = asyncio.Event()

    def stop(self) -> None:
        """Завершиться после текущей отправки."""
        self._stop.set()

    async def run(self) -> None:
        await self._guarded(self.recover)
        while not self._stop.is_set():
            await self._guarded(self.process_due)
            try:
                await asyncio.wait_for(self._stop.wait(), POLL_INTERVAL_SEC)
            except TimeoutError:
                pass

    async def _guarded(self, step: Callable[[], Awaitable[None]]) -> None:
        try:
            await step()
        except Exception:
            log.exception("greeting scheduler step failed")

    async def recover(self) -> None:
        """Прерванные отправки не повторяем: неизвестно, дошло ли сообщение."""
        for g in await self._greetings.list_interrupted():
            await self._fail(g, texts.GREETING_ERR_INTERRUPTED)

    async def process_due(self, now: datetime | None = None) -> None:
        now = now or datetime.now(UTC)
        for g in await self._greetings.list_due(now):
            if self._stop.is_set():
                return
            if await self._greetings.claim(g.id):
                await self._send(g, now)

    async def _send(self, g: Greeting, now: datetime) -> None:
        if now - g.send_at > MAX_LATENESS:
            await self._fail(g, texts.GREETING_ERR_TOO_LATE)
            return
        user = await self._users.get(g.user_id)
        if user is None or user.is_banned:
            await self._fail(g, texts.GREETING_ERR_BANNED)
            return

        try:
            await deliver(
                self._bot, g.user_id, text=g.text, photos=g.photos, link=g.link
            )
        except TelegramForbiddenError:
            await self._users.mark_blocked(g.user_id)
            await self._fail(g, texts.GREETING_ERR_BLOCKED)
        except PartialDeliveryError as e:
            await self._fail(g, texts.GREETING_ERR_PARTIAL.format(error=e))
        except (TelegramNetworkError, TelegramServerError, TelegramRetryAfter) as e:
            delay = min(_RETRY_BASE_SEC * 2 ** min(g.attempts, 10), _RETRY_MAX_SEC)
            log.warning("greeting %d: %s, next try in %d sec", g.id, e, delay)
            await self._greetings.release(g.id, now + timedelta(seconds=delay))
        except TelegramBadRequest as e:
            await self._fail(g, e.message)
        except Exception as e:
            log.exception("greeting %d failed", g.id)
            await self._fail(g, str(e) or type(e).__name__)
        else:
            await self._greetings.mark_sent(g.id)
            log.info("greeting %d sent", g.id)
            await self._notify(g, texts.GREETING_REPORT_SENT)

    async def _fail(self, g: Greeting, error: str) -> None:
        log.warning("greeting %d failed: %s", g.id, error)
        await self._greetings.mark_failed(g.id, error)
        await self._notify(g, texts.GREETING_REPORT_FAILED, error=error)

    async def _notify(self, g: Greeting, template: str, *, error: str = "") -> None:
        name = display_name(await self._users.get(g.user_id), g.user_id)
        try:
            await self._bot.send_message(
                g.created_by,
                template.format(
                    id=g.id, name=html.escape(name), error=html.escape(error)
                ),
                parse_mode=ParseMode.HTML,
            )
        except TelegramAPIError:
            log.exception("failed to report greeting %d to its author", g.id)
