from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from aiogram import Bot
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramRetryAfter,
)
from aiogram.types import InlineKeyboardMarkup

from bot.repositories import UsersRepo

log = logging.getLogger(__name__)

# Запас от лимита Telegram ~30 msg/sec
DEFAULT_RATE_PER_SEC = 25

# Лимит подписи к медиа для ботов. У Telegram Premium в клиенте лимит 4096,
# поэтому админ может прислать медиа с подписью, которую бот скопировать не сможет.
CAPTION_LIMIT = 1024

# Ошибки, которые относятся к самому исходному сообщению, а не к получателю:
# повторять их для каждого из тысяч получателей бессмысленно.
_FATAL_SOURCE_ERRORS = (
    "caption is too long",
    "text is too long",
    "message to copy not found",
    "message_id_invalid",
    "wrong file identifier",
    "button_url_invalid",
    "reply markup is too long",
    "inline keyboard button url invalid",
)


class SourceMessageError(Exception):
    """Рассылка невозможна: проблема в исходном сообщении или клавиатуре."""


@dataclass
class BroadcastResult:
    sent: int = 0
    blocked: int = 0
    errors: int = 0
    aborted_reason: str | None = None


def tg_length(text: str) -> int:
    """Длина строки в кодовых единицах UTF-16 — так её считает Telegram."""
    return len(text.encode("utf-16-le")) // 2


def caption_overflow(caption: str | None) -> int | None:
    """Вернуть длину подписи, если она превышает лимит бота, иначе None."""
    if not caption:
        return None
    length = tg_length(caption)
    return length if length > CAPTION_LIMIT else None


async def get_recipients(
    users_repo: UsersRepo,
    tournament_id: int | None,
) -> list[int]:
    if tournament_id is None:
        return await users_repo.all_active_ids()
    return await users_repo.subscribed_active_ids(tournament_id)


async def broadcast(
    bot: Bot,
    users_repo: UsersRepo,
    recipients: list[int],
    source_chat_id: int,
    source_message_id: int,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
    rate_per_sec: int = DEFAULT_RATE_PER_SEC,
) -> BroadcastResult:
    """Copy a source message to each recipient with rate-limiting and error handling."""
    result = BroadcastResult()
    delay = 1.0 / max(rate_per_sec, 1)

    for user_id in recipients:
        try:
            await _send_one(
                bot, users_repo, user_id, source_chat_id, source_message_id,
                reply_markup, result,
            )
        except SourceMessageError as e:
            result.aborted_reason = str(e)
            log.error("broadcast aborted after %d sent: %s", result.sent, e)
            break
        await asyncio.sleep(delay)

    log.info(
        "broadcast finished: sent=%d blocked=%d errors=%d aborted=%s",
        result.sent,
        result.blocked,
        result.errors,
        result.aborted_reason,
    )
    return result


async def _send_one(
    bot: Bot,
    users_repo: UsersRepo,
    user_id: int,
    source_chat_id: int,
    source_message_id: int,
    reply_markup: InlineKeyboardMarkup | None,
    result: BroadcastResult,
) -> None:
    try:
        await bot.copy_message(
            chat_id=user_id,
            from_chat_id=source_chat_id,
            message_id=source_message_id,
            reply_markup=reply_markup,
        )
        result.sent += 1
    except TelegramRetryAfter as e:
        log.warning("rate limited, sleeping %s seconds", e.retry_after)
        await asyncio.sleep(e.retry_after)
        try:
            await bot.copy_message(
                chat_id=user_id,
                from_chat_id=source_chat_id,
                message_id=source_message_id,
                reply_markup=reply_markup,
            )
            result.sent += 1
        except TelegramBadRequest as retry_error:
            _raise_if_fatal(retry_error)
            log.exception("retry after RetryAfter failed for user_id=%s", user_id)
            result.errors += 1
        except Exception:
            log.exception("retry after RetryAfter failed for user_id=%s", user_id)
            result.errors += 1
    except TelegramForbiddenError:
        await users_repo.mark_blocked(user_id)
        result.blocked += 1
    except TelegramBadRequest as e:
        _raise_if_fatal(e)
        msg = (e.message or "").lower()
        if "chat not found" in msg or "user is deactivated" in msg or "blocked" in msg:
            await users_repo.mark_blocked(user_id)
            result.blocked += 1
        else:
            log.exception("bad request for user_id=%s", user_id)
            result.errors += 1
    except Exception:
        log.exception("unexpected error for user_id=%s", user_id)
        result.errors += 1


def _raise_if_fatal(error: TelegramBadRequest) -> None:
    msg = (error.message or "").lower()
    if any(fatal in msg for fatal in _FATAL_SOURCE_ERRORS):
        raise SourceMessageError(error.message or "bad request") from error
