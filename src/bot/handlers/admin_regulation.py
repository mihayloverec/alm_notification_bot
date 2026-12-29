from __future__ import annotations

import html

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from bot import texts
from bot.config import Config
from bot.keyboards import admin as admin_kb
from bot.keyboards.callbacks import AdminCB
from bot.middlewares.admin_only import AdminOnlyMiddleware
from bot.repositories import Regulation
from bot.services.regulation import RegulationError, RegulationService

router = Router(name="admin_regulation")
router.callback_query.middleware(AdminOnlyMiddleware())


def _render_status(current: Regulation | None, config: Config) -> str:
    if current is None:
        text = texts.REGULATION_NOT_LOADED
    else:
        text = texts.REGULATION_STATUS.format(
            when=f"{current.updated_at.astimezone(config.timezone):%d.%m.%Y %H:%M}",
            tz=config.timezone,
            chars=len(current.text),
        )
    if not config.opencode_api_key:
        text += texts.REGULATION_WARN_NO_KEY
    return text


@router.callback_query(AdminCB.filter(F.action == "regulation"))
async def cb_regulation(
    callback: CallbackQuery,
    state: FSMContext,
    config: Config,
    regulation: RegulationService,
) -> None:
    await state.clear()
    await callback.message.edit_text(
        _render_status(await regulation.current(), config),
        reply_markup=admin_kb.regulation_card(),
    )
    await callback.answer()


@router.callback_query(AdminCB.filter(F.action == "regulation_refresh"))
async def cb_regulation_refresh(
    callback: CallbackQuery, config: Config, regulation: RegulationService
) -> None:
    await callback.answer()
    await callback.message.edit_text(texts.REGULATION_LOADING)
    try:
        await regulation.refresh()
        result = texts.REGULATION_UPDATED
    except RegulationError as e:
        result = texts.REGULATION_FAILED.format(error=html.escape(str(e)))
    status = _render_status(await regulation.current(), config)
    await callback.message.edit_text(
        f"{result}\n\n{status}", reply_markup=admin_kb.regulation_card()
    )
