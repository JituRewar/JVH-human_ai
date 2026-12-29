"""Local SQLite user-approved memory store, correction overrides, and context budgeting."""

from __future__ import annotations

import json
import math
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import CONTEXT_TOKEN_BUDGET, CONVERSATIONS_DIR, MEMORY_DB_PATH


def estimate_tokens(text: str) -> int:
    s = (text or "").strip()
    if not s:
        return 0
    non_ascii = sum(1 for c in s if ord(c) > 127)
    return max(math.ceil(len(s.split()) * 1.35), math.ceil((len(s) + non_ascii) / 4.0))


class MemoryStore:
    """Strict user_id/profile_id-isolated SQLite store for user-approved memories."""

    def __init__(self, db_path: Path = MEMORY_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    user_id TEXT NOT NULL,
                    profile_id TEXT NOT NULL,
                    key TEXT NOT NULL,
                    value TEXT NOT NULL,
                    approved INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL,
                    source TEXT DEFAULT '',
                    PRIMARY KEY (user_id, profile_id, key)
                )
                """
            )
            conn.commit()

    def set_memory(
        self,
        user_id: str,
        profile_id: str,
        key: str,
        value: str,
        *,
        approved: bool = True,
        source: str = "user_explicit",
    ) -> None:
        k = key.strip().lower()
        v = value.strip()
        if not k or not v:
            return
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO memories (user_id, profile_id, key, value, approved, updated_at, source)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, profile_id, key) DO UPDATE SET
                    value = excluded.value,
                    approved = excluded.approved,
                    updated_at = excluded.updated_at,
                    source = excluded.source
                """,
                (user_id, profile_id, k, v, 1 if approved else 0, now, source),
            )
            conn.commit()

    def get_memories(self, user_id: str, profile_id: str, *, approved_only: bool = True) -> dict[str, str]:
        q = "SELECT key, value FROM memories WHERE user_id = ? AND profile_id = ?"
        if approved_only:
            q += " AND approved = 1"
        with self._connect() as conn:
            rows = conn.execute(q, (user_id, profile_id)).fetchall()
        return {row["key"]: row["value"] for row in rows}

    def forget(self, user_id: str, profile_id: str, key: str) -> bool:
        k = key.strip().lower()
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM memories WHERE user_id = ? AND profile_id = ? AND key = ?",
                (user_id, profile_id, k),
            )
            conn.commit()
            return cur.rowcount > 0

    def forget_all(self, user_id: str, profile_id: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM memories WHERE user_id = ? AND profile_id = ?",
                (user_id, profile_id),
            )
            conn.commit()
            return cur.rowcount

    def render_prompt_block(self, user_id: str, profile_id: str) -> str:
        mems = self.get_memories(user_id, profile_id, approved_only=True)
        if not mems:
            return ""
        items = "; ".join(f"{k}={v}" for k, v in sorted(mems.items()))
        return f"Saved user-approved facts (about the user, NOT you): {items}."


def extract_correction_overrides(history: list[dict[str, str]] | None, current_msg: str) -> dict[str, str]:
    """Detect explicit inline corrections like "It's actually KavyaAI, not KaviAI"."""
    overrides: dict[str, str] = {}
    texts = [m.get("content", "") for m in (history or []) if m.get("role") == "user"] + [current_msg]
    pat_a = re.compile(
        r"(?:correction[:\s]+)?(?:it'?s|is)\s+(?:actually\s+)?([A-Za-z0-9_.\-]{2,40})[,\s]+not\s+([A-Za-z0-9_.\-]{2,40})",
        re.I,
    )
    pat_b = re.compile(
        r"not\s+([A-Za-z0-9_.\-]{2,40})[,\s]+(?:it'?s|use)\s+(?:actually\s+)?([A-Za-z0-9_.\-]{2,40})",
        re.I,
    )
    for t in texts:
        for m in pat_a.finditer(t):
            new_val, old_val = m.group(1).strip(".,!?;:\"'"), m.group(2).strip(".,!?;:\"'")
            if old_val.lower() != new_val.lower():
                overrides[old_val] = new_val
        for m in pat_b.finditer(t):
            old_val, new_val = m.group(1).strip(".,!?;:\"'"), m.group(2).strip(".,!?;:\"'")
            if old_val.lower() != new_val.lower():
                overrides[old_val] = new_val
    return overrides


def extract_user_name(history: list[dict[str, str]] | None, current_msg: str) -> str | None:
    texts = [m.get("content", "") for m in (history or []) if m.get("role") == "user"] + [current_msg]
    name: str | None = None
    for t in texts:
        m = re.search(r"\bmy\s+name\s+is\s+([A-Z][a-zA-Z]{1,25})\b", t)
        if m:
            name = m.group(1)
    return name


def trim_history_to_budget(
    history: list[dict[str, str]] | None,
    budget_tokens: int = CONTEXT_TOKEN_BUDGET,
) -> list[dict[str, str]]:
    """Keep the newest messages that fit within the token budget (preserving turn order)."""
    if not history:
        return []
    kept: list[dict[str, str]] = []
    used = 0
    for msg in reversed(history):
        role = msg.get("role")
        content = (msg.get("content") or "").strip()
        if role not in ("user", "assistant") or not content:
            continue
        cost = estimate_tokens(content) + 4
        if kept and used + cost > budget_tokens:
            break
        kept.insert(0, {"role": role, "content": content})
        used += cost
    return kept


def save_conversation_jsonl(session_id: str, messages: list[dict[str, Any]]) -> Path:
    CONVERSATIONS_DIR.mkdir(parents=True, exist_ok=True)
    path = CONVERSATIONS_DIR / f"{session_id}.jsonl"
    lines = [json.dumps(m, ensure_ascii=False) for m in messages]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return path
