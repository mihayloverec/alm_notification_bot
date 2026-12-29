from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime

import aiosqlite

# В БД время хранится строкой в UTC: такой формат сравнивается лексикографически.
_TS_FORMAT = "%Y-%m-%d %H:%M:%S"

_COLUMNS = (
    "id, user_id, created_by, text, photos, link, send_at, attempts, status, error"
)

STATUS_PENDING = "pending"
STATUS_SENDING = "sending"
STATUS_SENT = "sent"
STATUS_FAILED = "failed"
STATUS_CANCELLED = "cancelled"


@dataclass(frozen=True)
class Greeting:
    id: int
    user_id: int
    created_by: int
    text: str  # HTML
    photos: list[str]  # file_id, от 0 до 2
    link: str | None
    send_at: datetime  # aware, UTC
    attempts: int
    status: str
    error: str | None


class GreetingsRepo:
    def __init__(self, conn: aiosqlite.Connection) -> None:
        self._conn = conn

    async def create(
        self,
        *,
        user_id: int,
        created_by: int,
        text: str,
        photos: list[str],
        link: str | None,
        send_at: datetime,
    ) -> int:
        ts = _to_db(send_at)
        cur = await self._conn.execute(
            """
            INSERT INTO greetings
                (user_id, created_by, text, photos, link, send_at, next_attempt_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (user_id, created_by, text, json.dumps(photos), link, ts, ts),
        )
        await self._conn.commit()
        return cur.lastrowid

    async def get(self, greeting_id: int) -> Greeting | None:
        rows = await self._select("WHERE id = ?", (greeting_id,))
        return rows[0] if rows else None

    async def count_pending(self) -> int:
        async with self._conn.execute(
            "SELECT COUNT(*) AS n FROM greetings WHERE status = 'pending'"
        ) as cur:
            row = await cur.fetchone()
        return int(row["n"])

    async def list_pending(self, offset: int, limit: int) -> list[Greeting]:
        return await self._select(
            "WHERE status = 'pending' ORDER BY send_at, id LIMIT ? OFFSET ?",
            (limit, offset),
        )

    async def list_due(self, now: datetime) -> list[Greeting]:
        return await self._select(
            "WHERE status = 'pending' AND next_attempt_at <= ? ORDER BY send_at, id",
            (_to_db(now),),
        )

    async def list_interrupted(self) -> list[Greeting]:
        """Поздравления, на отправке которых бот был остановлен."""
        return await self._select("WHERE status = 'sending' ORDER BY id", ())

    async def cancel(self, greeting_id: int) -> bool:
        """False — уже отправлено, отправляется или отменено."""
        return await self._transition(
            greeting_id, "status = 'cancelled'", (), from_status=STATUS_PENDING
        )

    async def claim(self, greeting_id: int) -> bool:
        """Атомарно забрать в отправку, чтобы не отправить дважды или после отмены."""
        return await self._transition(
            greeting_id,
            "status = 'sending', attempts = attempts + 1",
            (),
            from_status=STATUS_PENDING,
        )

    async def release(self, greeting_id: int, next_attempt_at: datetime) -> None:
        """Вернуть в очередь для повторной попытки."""
        await self._transition(
            greeting_id,
            "status = 'pending', next_attempt_at = ?",
            (_to_db(next_attempt_at),),
            from_status=STATUS_SENDING,
        )

    async def mark_sent(self, greeting_id: int) -> None:
        await self._transition(
            greeting_id, "status = 'sent'", (), from_status=STATUS_SENDING
        )

    async def mark_failed(self, greeting_id: int, error: str) -> None:
        await self._transition(
            greeting_id,
            "status = 'failed', error = ?",
            (error,),
            from_status=STATUS_SENDING,
        )

    async def _transition(
        self, greeting_id: int, assignments: str, params: tuple, *, from_status: str
    ) -> bool:
        cur = await self._conn.execute(
            f"UPDATE greetings SET {assignments} WHERE id = ? AND status = ?",
            (*params, greeting_id, from_status),
        )
        await self._conn.commit()
        return cur.rowcount > 0

    async def _select(self, tail: str, params: tuple) -> list[Greeting]:
        async with self._conn.execute(
            f"SELECT {_COLUMNS} FROM greetings {tail}", params
        ) as cur:
            rows = await cur.fetchall()
        return [_row_to_greeting(r) for r in rows]


def _to_db(value: datetime) -> str:
    return value.astimezone(UTC).strftime(_TS_FORMAT)


def _row_to_greeting(row: aiosqlite.Row) -> Greeting:
    return Greeting(
        id=row["id"],
        user_id=row["user_id"],
        created_by=row["created_by"],
        text=row["text"],
        photos=json.loads(row["photos"]),
        link=row["link"],
        send_at=datetime.strptime(row["send_at"], _TS_FORMAT).replace(tzinfo=UTC),
        attempts=row["attempts"],
        status=row["status"],
        error=row["error"],
    )
