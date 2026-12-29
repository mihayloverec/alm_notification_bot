from __future__ import annotations

import os
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

DEFAULT_OPENCODE_BASE_URL = "https://opencode.ai/inference/go/openai/v1"
DEFAULT_OPENCODE_MODEL = "deepseek-v4.1-flash"


@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_ids: frozenset[int]
    db_path: str
    log_level: str
    timezone: ZoneInfo
    # Вопросы по регламенту. Без ключа или документа раздел просто недоступен.
    google_doc_id: str = ""
    opencode_api_key: str = ""
    opencode_base_url: str = DEFAULT_OPENCODE_BASE_URL
    opencode_model: str = DEFAULT_OPENCODE_MODEL

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.admin_ids


def load_config() -> Config:
    load_dotenv()

    bot_token = os.getenv("BOT_TOKEN", "").strip()
    if not bot_token:
        raise RuntimeError("BOT_TOKEN is required")

    raw_admins = os.getenv("ADMIN_IDS", "").strip()
    if not raw_admins:
        raise RuntimeError("ADMIN_IDS is required (comma-separated Telegram user_ids)")
    try:
        admin_ids = frozenset(int(x) for x in raw_admins.split(",") if x.strip())
    except ValueError as e:
        raise RuntimeError(f"ADMIN_IDS must contain integers: {e}") from e
    if not admin_ids:
        raise RuntimeError("ADMIN_IDS must contain at least one id")

    db_path = os.getenv("DB_PATH", "/app/data/bot.db").strip()
    log_level = os.getenv("LOG_LEVEL", "INFO").strip().upper()

    tz_name = os.getenv("TIMEZONE", "").strip() or "Asia/Ho_Chi_Minh"
    try:
        timezone = ZoneInfo(tz_name)
    except (KeyError, ValueError, OSError) as e:
        raise RuntimeError(
            f"TIMEZONE must be an IANA name like Europe/Moscow, got {tz_name!r}"
        ) from e

    return Config(
        bot_token=bot_token,
        admin_ids=admin_ids,
        db_path=db_path,
        log_level=log_level,
        timezone=timezone,
        google_doc_id=os.getenv("GOOGLE_DOC_ID", "").strip(),
        opencode_api_key=os.getenv("OPENCODE_API_KEY", "").strip(),
        opencode_base_url=(
            os.getenv("OPENCODE_BASE_URL", "").strip() or DEFAULT_OPENCODE_BASE_URL
        ).rstrip("/"),
        opencode_model=os.getenv("OPENCODE_MODEL", "").strip() or DEFAULT_OPENCODE_MODEL,
    )
