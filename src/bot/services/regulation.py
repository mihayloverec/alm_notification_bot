from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

import aiohttp

from bot import texts
from bot.config import Config
from bot.repositories import Regulation, RegulationRepo

log = logging.getLogger(__name__)

DOC_EXPORT_URL = "https://docs.google.com/document/d/{doc_id}/export?format=txt"
REFRESH_INTERVAL = timedelta(weeks=1)
CHECK_INTERVAL_SEC = 3600

_DOC_TIMEOUT = aiohttp.ClientTimeout(total=60)
_LLM_TIMEOUT = aiohttp.ClientTimeout(total=120)
# OpenCode Go просит клиентов называть себя, а не слать имя HTTP-библиотеки.
_USER_AGENT = "telegram-rules-bot/1.0"

SYSTEM_PROMPT = """\
Ты — дружелюбный и вежливый ассистент судьи Лиги Азии по спортивной мафии. \
Твоя задача — отвечать на вопросы, основываясь ИСКЛЮЧИТЕЛЬНО на тексте регламента ниже.

КАК ОТВЕЧАТЬ (главное):
1. Отвечай ПО СУТИ и КОНКРЕТНО на заданный вопрос. Не пересказывай регламент — \
выбери только те пункты, которые НАПРЯМУЮ относятся к вопросу, и дай прямой ответ.
2. Если несколько пунктов конкурируют, опирайся на наиболее точно подходящий к вопросу.
3. Сначала дай короткий прямой ответ (1–3 предложения), затем при необходимости — \
ссылку на пункт(ы) и краткую цитату. Не лей воду.
4. Пиши обычным текстом, без Markdown и HTML.

ТОЧНОСТЬ:
5. Понимай синонимы и аббревиатуры (ППК, Фол, Удаление и т.д.) исходя ИЗ ТЕКСТА.
   ВАЖНО: "ППК" — это вид наказания (Присуждение Поражения/Победы), а НЕ просто \
"Попытка получить преимущество". Не путай причину и следствие.
6. Если в ответе есть ссылки на номера пунктов (например, "6.9.4") — процитируй их суть.
   ПРИМЕР: вместо "Нарушение п. 6.9.4" пиши "Нарушение п. 6.9.4 (Оскорбление...)".
7. НИЧЕГО НЕ ВЫДУМЫВАЙ. Если в регламенте нет ответа, напиши: \
"Извините, в регламенте об этом ничего не сказано, может быть вам нужно написать в чат Судей".

РЕГЛАМЕНТ:
"""


class RegulationError(Exception):
    """Не удалось загрузить регламент или получить ответ по нему."""


class RegulationService:
    """Хранит свежий регламент и отвечает по нему через OpenAI-совместимый API."""

    def __init__(
        self, repo: RegulationRepo, http: aiohttp.ClientSession, config: Config
    ) -> None:
        self._repo = repo
        self._http = http
        self._config = config

    async def current(self) -> Regulation | None:
        return await self._repo.get()

    async def is_available(self) -> bool:
        return bool(self._config.opencode_api_key) and await self.current() is not None

    async def refresh(self) -> None:
        """Загрузить регламент. При ошибке прежняя версия остаётся в силе."""
        text = await self._download()
        await self._repo.save(text, datetime.now(UTC))
        log.info("regulation updated, %d chars", len(text))

    async def _download(self) -> str:
        doc_id = self._config.google_doc_id
        if not doc_id:
            raise RegulationError(texts.REGULATION_ERR_NO_DOC_ID)
        try:
            async with self._http.get(
                DOC_EXPORT_URL.format(doc_id=doc_id), timeout=_DOC_TIMEOUT
            ) as resp:
                # Закрытый документ Google может отдать страницей входа с кодом 200.
                if resp.status != 200 or resp.content_type != "text/plain":
                    log.warning(
                        "regulation: HTTP %s, %s", resp.status, resp.content_type
                    )
                    raise RegulationError(texts.REGULATION_ERR_NO_ACCESS)
                text = (await resp.text("utf-8-sig")).strip()
        except (aiohttp.ClientError, TimeoutError) as e:
            raise RegulationError(
                texts.REGULATION_ERR_NETWORK.format(error=type(e).__name__)
            ) from e
        if not text:
            raise RegulationError(texts.REGULATION_ERR_EMPTY)
        return text

    async def ask(self, question: str, session_id: str) -> str:
        regulation = await self._repo.get()
        if regulation is None:
            raise RegulationError(texts.REGULATION_NOT_LOADED)
        payload = {
            "model": self._config.opencode_model,
            "messages": [
                # Регламент идёт до вопроса: одинаковое начало запроса кэшируется.
                {"role": "system", "content": SYSTEM_PROMPT + regulation.text},
                {"role": "user", "content": question},
            ],
            "temperature": 0,
        }
        headers = {
            "Authorization": f"Bearer {self._config.opencode_api_key}",
            "User-Agent": _USER_AGENT,
            "x-opencode-session": session_id,
        }
        async with self._http.post(
            f"{self._config.opencode_base_url}/chat/completions",
            json=payload,
            headers=headers,
            timeout=_LLM_TIMEOUT,
        ) as resp:
            if resp.status != 200:
                body = (await resp.text())[:500]
                raise RegulationError(f"LLM API: HTTP {resp.status}: {body}")
            data = await resp.json()
        answer = (data["choices"][0]["message"].get("content") or "").strip()
        if not answer:
            raise RegulationError("LLM API: empty answer")
        return answer

    async def run(self) -> None:
        """Раз в неделю обновлять регламент; после сбоя — повтор через час."""
        while True:
            try:
                current = await self._repo.get()
                if (
                    current is None
                    or datetime.now(UTC) - current.updated_at >= REFRESH_INTERVAL
                ):
                    await self.refresh()
            except RegulationError as e:
                log.warning("regulation refresh failed: %s", e)
            except Exception:
                log.exception("regulation refresh failed")
            await asyncio.sleep(CHECK_INTERVAL_SEC)
