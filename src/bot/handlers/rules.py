from __future__ import annotations

import logging
from uuid import uuid4

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from bot import texts
from bot.keyboards import user as user_kb
from bot.keyboards.callbacks import MenuCB
from bot.services.regulation import RegulationService
from bot.states import AskRules

log = logging.getLogger(__name__)

router = Router(name="rules")

MAX_QUESTION_LENGTH = 1000
MESSAGE_LIMIT = 4000  # лимит Telegram — 4096, оставляем запас на эмодзи

# Кому сейчас готовим ответ: по одному вопросу за раз, это и защита от флуда.
_busy: set[int] = set()


@router.callback_query(MenuCB.filter(F.action == "rules"))
async def cb_rules_start(
    callback: CallbackQuery, state: FSMContext, regulation: RegulationService
) -> None:
    if not await regulation.is_available():
        await callback.message.edit_text(
            texts.RULES_UNAVAILABLE, reply_markup=user_kb.empty_back()
        )
        await callback.answer()
        return
    await state.set_state(AskRules.waiting_for_question)
    await state.update_data(session_id=str(uuid4()))
    await callback.message.edit_text(
        texts.RULES_ENTER_QUESTION, reply_markup=user_kb.empty_back()
    )
    await callback.answer()


@router.message(AskRules.waiting_for_question)
async def msg_rules_question(
    message: Message, state: FSMContext, regulation: RegulationService
) -> None:
    question = (message.text or "").strip()
    if not question:
        await message.answer(texts.RULES_TEXT_EXPECTED)
        return
    if len(question) > MAX_QUESTION_LENGTH:
        await message.answer(texts.RULES_TOO_LONG.format(limit=MAX_QUESTION_LENGTH))
        return

    user_id = message.from_user.id
    if user_id in _busy:
        await message.answer(texts.RULES_BUSY)
        return
    _busy.add(user_id)
    try:
        session_id = (await state.get_data())["session_id"]
        await message.answer(texts.RULES_SEARCHING)
        answer = await regulation.ask(question, session_id)
    except Exception:
        log.exception("rules: failed to answer user_id=%s", user_id)
        await message.answer(texts.RULES_FAILED, reply_markup=user_kb.to_main_menu())
        return
    finally:
        _busy.discard(user_id)

    parts = split_message(answer)
    for i, part in enumerate(parts, start=1):
        # Ответ модели — обычный текст: символ «<» не должен ломать отправку.
        await message.answer(
            part,
            parse_mode=None,
            reply_markup=user_kb.to_main_menu() if i == len(parts) else None,
        )


def split_message(text: str, limit: int = MESSAGE_LIMIT) -> list[str]:
    """Разбить текст на сообщения, по возможности по границам строк или слов."""
    parts = []
    while len(text) > limit:
        cut = text.rfind("\n", 1, limit)
        if cut == -1:
            cut = text.rfind(" ", 1, limit)
        if cut == -1:
            cut = limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    if text:
        parts.append(text)
    return parts
