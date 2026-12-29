from __future__ import annotations

from aiogram.exceptions import TelegramBadRequest

from bot.services import broadcast as broadcast_service


def test_caption_within_limit_is_ok():
    assert broadcast_service.caption_overflow(None) is None
    assert broadcast_service.caption_overflow("") is None
    assert broadcast_service.caption_overflow("a" * 1024) is None


def test_caption_over_limit_returns_length():
    assert broadcast_service.caption_overflow("a" * 1025) == 1025


def test_caption_length_counts_utf16_units():
    # Эмодзи вне BMP занимают 2 единицы UTF-16 — Telegram считает именно так
    caption = "🎾" * 513  # 1026 единиц
    assert broadcast_service.caption_overflow(caption) == 1026


class _FakeMethod:
    def __init__(self) -> None:
        self.chat_id = 0


def _bad_request(text: str) -> TelegramBadRequest:
    return TelegramBadRequest(method=_FakeMethod(), message=text)


class _FakeBot:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[int] = []

    async def copy_message(self, *, chat_id: int, **kwargs) -> None:
        self.calls.append(chat_id)
        if self.error is not None:
            raise self.error


async def test_broadcast_aborts_on_source_error(users_repo):
    for uid in (1, 2, 3):
        await users_repo.upsert(uid, None, None)
    bot = _FakeBot(_bad_request("Bad Request: message caption is too long"))

    result = await broadcast_service.broadcast(
        bot=bot,
        users_repo=users_repo,
        recipients=[1, 2, 3],
        source_chat_id=100,
        source_message_id=5,
        rate_per_sec=1000,
    )

    assert bot.calls == [1]  # не долбим всех получателей одной и той же ошибкой
    assert result.sent == 0
    assert result.errors == 0
    assert result.aborted_reason is not None
    assert "caption is too long" in result.aborted_reason


async def test_broadcast_continues_on_recipient_error(users_repo):
    for uid in (1, 2, 3):
        await users_repo.upsert(uid, None, None)
    bot = _FakeBot(_bad_request("Bad Request: CHAT_WRITE_FORBIDDEN"))

    result = await broadcast_service.broadcast(
        bot=bot,
        users_repo=users_repo,
        recipients=[1, 2, 3],
        source_chat_id=100,
        source_message_id=5,
        rate_per_sec=1000,
    )

    assert bot.calls == [1, 2, 3]
    assert result.errors == 3
    assert result.aborted_reason is None
