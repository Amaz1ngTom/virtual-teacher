from __future__ import annotations

import json
import hashlib
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _title_from_text(text: str, *, max_length: int = 24) -> str:
    normalized = " ".join(text.strip().split())
    if not normalized:
        return "新的学习问答"
    if len(normalized) <= max_length:
        return normalized
    return f"{normalized[:max_length].rstrip()}…"


class SQLiteConversationStore:
    """UI-facing free-chat history, separate from LangGraph checkpoints."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(self.path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock, self._connection:
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._connection.execute(
                """
                CREATE TABLE IF NOT EXISTS conversation_sessions (
                    thread_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    lesson_id TEXT NOT NULL DEFAULT 'default',
                    teaching_state_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            columns = {
                str(row[1])
                for row in self._connection.execute(
                    "PRAGMA table_info(conversation_sessions)"
                ).fetchall()
            }
            if "persona_id" not in columns:
                self._connection.execute(
                    "ALTER TABLE conversation_sessions "
                    "ADD COLUMN persona_id TEXT NOT NULL DEFAULT 'teacher'"
                )
            self._connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_conversation_sessions_user_updated
                ON conversation_sessions(user_id, updated_at DESC)
                """
            )
            self._connection.execute(
                """
                CREATE TABLE IF NOT EXISTS conversation_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    thread_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                    text TEXT NOT NULL,
                    emotion TEXT,
                    speech_rate REAL NOT NULL DEFAULT 1.0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(thread_id) REFERENCES conversation_sessions(thread_id)
                        ON DELETE CASCADE
                )
                """
            )
            message_columns = {
                str(row[1])
                for row in self._connection.execute(
                    "PRAGMA table_info(conversation_messages)"
                ).fetchall()
            }
            if "speech_rate" not in message_columns:
                self._connection.execute(
                    "ALTER TABLE conversation_messages "
                    "ADD COLUMN speech_rate REAL NOT NULL DEFAULT 1.0"
                )
            self._connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_conversation_messages_thread_id
                ON conversation_messages(thread_id, id)
                """
            )
            self._connection.execute(
                """
                CREATE TABLE IF NOT EXISTS temporary_threads (
                    user_id TEXT NOT NULL,
                    lesson_id TEXT NOT NULL,
                    thread_id TEXT NOT NULL UNIQUE,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(user_id, lesson_id)
                )
                """
            )
            self._connection.execute(
                """
                CREATE TABLE IF NOT EXISTS conversation_media (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    thread_id TEXT NOT NULL,
                    message_id INTEGER NOT NULL,
                    media_key TEXT NOT NULL,
                    media_token TEXT NOT NULL UNIQUE,
                    segment_index INTEGER NOT NULL,
                    segment_text TEXT NOT NULL,
                    job_id TEXT,
                    status TEXT NOT NULL DEFAULT 'queued',
                    relative_path TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(thread_id) REFERENCES conversation_sessions(thread_id)
                        ON DELETE CASCADE,
                    FOREIGN KEY(message_id) REFERENCES conversation_messages(id)
                        ON DELETE CASCADE,
                    UNIQUE(message_id, media_key, segment_index)
                )
                """
            )
            self._connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_conversation_media_generation
                ON conversation_media(message_id, media_key, segment_index)
                """
            )
            self._connection.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_conversation_media_job
                ON conversation_media(job_id) WHERE job_id IS NOT NULL
                """
            )

    def record_turn(
        self,
        *,
        user_id: str,
        thread_id: str,
        user_text: str | None,
        assistant_text: str,
        emotion: str | None,
        teaching_state: dict[str, Any] | None,
        speech_rate: float = 1.0,
        persona_id: str = "teacher",
    ) -> int:
        timestamp = _utc_now()
        title_source = user_text or assistant_text
        with self._lock, self._connection:
            self._connection.execute(
                """
                INSERT INTO conversation_sessions(
                    thread_id, user_id, title, lesson_id,
                    persona_id, teaching_state_json, created_at, updated_at
                ) VALUES (?, ?, ?, 'default', ?, ?, ?, ?)
                ON CONFLICT(thread_id) DO UPDATE SET
                    persona_id = excluded.persona_id,
                    teaching_state_json = excluded.teaching_state_json,
                    updated_at = excluded.updated_at
                """,
                (
                    thread_id,
                    user_id,
                    _title_from_text(title_source),
                    persona_id,
                    json.dumps(teaching_state, ensure_ascii=False)
                    if teaching_state is not None
                    else None,
                    timestamp,
                    timestamp,
                ),
            )
            if user_text:
                self._connection.execute(
                    """
                    INSERT INTO conversation_messages(
                        thread_id, role, text, emotion, created_at
                    ) VALUES (?, 'user', ?, NULL, ?)
                    """,
                    (thread_id, user_text, timestamp),
                )
            cursor = self._connection.execute(
                """
                INSERT INTO conversation_messages(
                    thread_id, role, text, emotion, speech_rate, created_at
                ) VALUES (?, 'assistant', ?, ?, ?, ?)
                """,
                (
                    thread_id,
                    assistant_text,
                    emotion,
                    min(1.4, max(0.6, float(speech_rate))),
                    timestamp,
                ),
            )
            return int(cursor.lastrowid)

    def list_sessions(self, user_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._connection.execute(
                """
                SELECT s.thread_id, s.title, s.persona_id, s.created_at, s.updated_at,
                       COUNT(m.id) AS message_count
                FROM conversation_sessions AS s
                LEFT JOIN conversation_messages AS m ON m.thread_id = s.thread_id
                WHERE s.user_id = ? AND s.lesson_id = 'default'
                GROUP BY s.thread_id
                ORDER BY s.updated_at DESC
                """,
                (user_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_session(self, user_id: str, thread_id: str) -> dict[str, Any] | None:
        with self._lock:
            session = self._connection.execute(
                """
                SELECT thread_id, title, lesson_id, persona_id, teaching_state_json,
                       created_at, updated_at
                FROM conversation_sessions
                WHERE user_id = ? AND thread_id = ?
                """,
                (user_id, thread_id),
            ).fetchone()
            if session is None:
                return None
            messages = self._connection.execute(
                """
                SELECT m.id, m.role, m.text, m.emotion, m.speech_rate, m.created_at,
                       EXISTS(
                           SELECT 1 FROM conversation_media AS cm
                           WHERE cm.message_id = m.id AND cm.status = 'completed'
                       ) AS has_video
                FROM conversation_messages AS m
                WHERE m.thread_id = ?
                ORDER BY m.id
                """,
                (thread_id,),
            ).fetchall()
        payload = dict(session)
        raw_state = payload.pop("teaching_state_json")
        payload["teaching_state"] = json.loads(raw_state) if raw_state else None
        payload["messages"] = [dict(row) for row in messages]
        return payload

    def owns_message(self, user_id: str, thread_id: str, message_id: int) -> bool:
        with self._lock:
            row = self._connection.execute(
                """
                SELECT 1
                FROM conversation_messages AS m
                JOIN conversation_sessions AS s ON s.thread_id = m.thread_id
                WHERE s.user_id = ? AND m.thread_id = ? AND m.id = ?
                  AND m.role = 'assistant'
                """,
                (user_id, thread_id, int(message_id)),
            ).fetchone()
        return row is not None

    def media_generation(self, message_id: int, media_key: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._connection.execute(
                """
                SELECT id, thread_id, message_id, media_key, media_token,
                       segment_index, segment_text, job_id, status,
                       relative_path, created_at, updated_at
                FROM conversation_media
                WHERE message_id = ? AND media_key = ?
                ORDER BY segment_index
                """,
                (int(message_id), media_key),
            ).fetchall()
        return [dict(row) for row in rows]

    def register_media_jobs(
        self,
        *,
        thread_id: str,
        message_id: int,
        media_key: str,
        segments: list[dict[str, Any]],
    ) -> None:
        timestamp = _utc_now()
        with self._lock, self._connection:
            for segment in segments:
                job = segment.get("video_job") or {}
                job_id = str(job.get("job_id") or "").strip()
                if not job_id:
                    continue
                segment_index = int(segment.get("index", 0))
                token_source = f"{thread_id}:{message_id}:{media_key}:{segment_index}"
                media_token = hashlib.sha256(token_source.encode("utf-8")).hexdigest()
                self._connection.execute(
                    """
                    INSERT INTO conversation_media(
                        thread_id, message_id, media_key, media_token,
                        segment_index, segment_text, job_id, status,
                        relative_path, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', NULL, ?, ?)
                    ON CONFLICT(message_id, media_key, segment_index) DO UPDATE SET
                        segment_text = excluded.segment_text,
                        job_id = excluded.job_id,
                        status = 'queued',
                        relative_path = NULL,
                        updated_at = excluded.updated_at
                    """,
                    (
                        thread_id,
                        int(message_id),
                        media_key,
                        media_token,
                        segment_index,
                        str(segment.get("text") or ""),
                        job_id,
                        timestamp,
                        timestamp,
                    ),
                )

    def media_by_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                """
                SELECT id, thread_id, message_id, media_key, media_token,
                       segment_index, segment_text, job_id, status, relative_path
                FROM conversation_media WHERE job_id = ?
                """,
                (job_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def media_by_token(self, media_token: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                """
                SELECT id, thread_id, message_id, media_key, media_token,
                       segment_index, segment_text, job_id, status, relative_path
                FROM conversation_media WHERE media_token = ?
                """,
                (media_token,),
            ).fetchone()
        return dict(row) if row is not None else None

    def mark_media_completed(self, job_id: str, relative_path: str) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                """
                UPDATE conversation_media
                SET status = 'completed', relative_path = ?, updated_at = ?
                WHERE job_id = ?
                """,
                (relative_path, _utc_now(), job_id),
            )

    def delete_media_generation(self, message_id: int, media_key: str) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                "DELETE FROM conversation_media WHERE message_id = ? AND media_key = ?",
                (int(message_id), media_key),
            )

    def media_for_thread(self, user_id: str, thread_id: str) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._connection.execute(
                """
                SELECT cm.* FROM conversation_media AS cm
                JOIN conversation_sessions AS s ON s.thread_id = cm.thread_id
                WHERE s.user_id = ? AND cm.thread_id = ?
                ORDER BY cm.message_id, cm.segment_index
                """,
                (user_id, thread_id),
            ).fetchall()
        return [dict(row) for row in rows]

    def delete_session(self, user_id: str, thread_id: str) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "DELETE FROM conversation_sessions WHERE user_id = ? AND thread_id = ?",
                (user_id, thread_id),
            )
            self._connection.execute(
                "DELETE FROM temporary_threads WHERE user_id = ? AND thread_id = ?",
                (user_id, thread_id),
            )
        return cursor.rowcount > 0

    def replace_temporary_thread(
        self, *, user_id: str, lesson_id: str, thread_id: str
    ) -> str | None:
        timestamp = _utc_now()
        with self._lock, self._connection:
            row = self._connection.execute(
                """
                SELECT thread_id FROM temporary_threads
                WHERE user_id = ? AND lesson_id = ?
                """,
                (user_id, lesson_id),
            ).fetchone()
            old_thread_id = str(row[0]) if row else None
            self._connection.execute(
                """
                INSERT INTO temporary_threads(user_id, lesson_id, thread_id, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, lesson_id) DO UPDATE SET
                    thread_id = excluded.thread_id,
                    updated_at = excluded.updated_at
                """,
                (user_id, lesson_id, thread_id, timestamp),
            )
        return old_thread_id if old_thread_id != thread_id else None

    def delete_temporary_thread(self, user_id: str, thread_id: str) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "DELETE FROM temporary_threads WHERE user_id = ? AND thread_id = ?",
                (user_id, thread_id),
            )
        return cursor.rowcount > 0

    def close(self) -> None:
        with self._lock:
            self._connection.close()
