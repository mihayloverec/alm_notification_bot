from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import aiosqlite


@dataclass(frozen=True)
class Regulation:
    text: str
    updated_at: datetime


class RegulationRepo:
    """Последняя загруженная версия регламента — всегда одна строка."""

    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn

    async def get(self) -> Regulation | None:
        async with self._conn.execute(
            "SELECT text, updated_at FROM regulation WHERE id = 1"
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        return Regulation(
            text=row["text"], updated_at=datetime.fromisoformat(row["updated_at"])
        )

    async def save(self, text: str, updated_at: datetime) -> None:
        await self._conn.execute(
            "INSERT INTO regulation (id, text, updated_at) VALUES (1, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET "
            "text = excluded.text, updated_at = excluded.updated_at",
            (text, updated_at.isoformat()),
        )
        await self._conn.commit()
