from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from config import settings


def _conn() -> sqlite3.Connection:
    Path(settings.sqlite_db_path).parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(settings.sqlite_db_path)


def init_db() -> None:
    with _conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS error_analyses (
                hash             TEXT PRIMARY KEY,
                error_text       TEXT,
                process_name     TEXT,
                robot_name       TEXT,
                first_seen       TEXT,
                last_seen        TEXT,
                occurrence_count INTEGER DEFAULT 1,
                xaml_snippet     TEXT,
                recommendation   TEXT,
                llm_call         INTEGER DEFAULT 1,
                jira_key         TEXT,
                jira_url         TEXT
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS scan_stats (
                id          INTEGER PRIMARY KEY CHECK (id = 1),
                total_errors INTEGER DEFAULT 0,
                cache_hits   INTEGER DEFAULT 0,
                llm_calls    INTEGER DEFAULT 0
            )
        """)
        conn.execute("INSERT OR IGNORE INTO scan_stats (id) VALUES (1)")
        existing = {r[1] for r in conn.execute("PRAGMA table_info(error_analyses)").fetchall()}
        if "jira_key" not in existing:
            conn.execute("ALTER TABLE error_analyses ADD COLUMN jira_key TEXT")
        if "jira_url" not in existing:
            conn.execute("ALTER TABLE error_analyses ADD COLUMN jira_url TEXT")


def compute_hash(text: str) -> str:
    normalized = " ".join(text.split())
    return hashlib.md5(normalized.encode()).hexdigest()


def get_cached(hash_: str) -> dict | None:
    with _conn() as conn:
        row = conn.execute(
            "SELECT * FROM error_analyses WHERE hash = ?", (hash_,)
        ).fetchone()
    if not row:
        return None
    cols = ["hash", "error_text", "process_name", "robot_name", "first_seen",
            "last_seen", "occurrence_count", "xaml_snippet", "recommendation", "llm_call",
            "jira_key", "jira_url"]
    return dict(zip(cols, row))


def save(hash_: str, error_row: dict, xaml_snippet: str, recommendation: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as conn:
        conn.execute("""
            INSERT INTO error_analyses
                (hash, error_text, process_name, robot_name, first_seen, last_seen,
                 occurrence_count, xaml_snippet, recommendation, llm_call)
            VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, 1)
        """, (
            hash_,
            error_row.get("message", ""),
            error_row.get("process", ""),
            error_row.get("robot_name", ""),
            now, now,
            xaml_snippet,
            recommendation,
        ))
        conn.execute("UPDATE scan_stats SET total_errors = total_errors + 1, llm_calls = llm_calls + 1 WHERE id = 1")


def set_jira(hash_: str, key: str, url: str) -> None:
    with _conn() as conn:
        conn.execute(
            "UPDATE error_analyses SET jira_key = ?, jira_url = ? WHERE hash = ?",
            (key, url, hash_),
        )


def bump_occurrence(hash_: str) -> None:
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as conn:
        conn.execute(
            "UPDATE error_analyses SET occurrence_count = occurrence_count + 1, last_seen = ? WHERE hash = ?",
            (now, hash_),
        )
        conn.execute("UPDATE scan_stats SET total_errors = total_errors + 1, cache_hits = cache_hits + 1 WHERE id = 1")


def get_all_errors(limit: int = 100, offset: int = 0) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT * FROM error_analyses ORDER BY last_seen DESC LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    cols = ["hash", "error_text", "process_name", "robot_name", "first_seen",
            "last_seen", "occurrence_count", "xaml_snippet", "recommendation", "llm_call",
            "jira_key", "jira_url"]
    return [dict(zip(cols, r)) for r in rows]


def get_error(hash_: str) -> dict | None:
    return get_cached(hash_)


def get_stats() -> dict:
    with _conn() as conn:
        row = conn.execute("SELECT total_errors, cache_hits, llm_calls FROM scan_stats WHERE id = 1").fetchone()
    if not row:
        return {"total_errors": 0, "cache_hits": 0, "llm_calls": 0, "cache_hit_rate": 0.0}
    total, hits, llm = row
    return {
        "total_errors": total,
        "cache_hits": hits,
        "llm_calls": llm,
        "cache_hit_rate": round(hits / total, 2) if total > 0 else 0.0,
    }
