"""
SQLite persistence layer.

Stores:
  - news_items: deduplicated news with AI analysis attached
  - source_status: last successful sync / health per data source
  - signals_history: a log of every VERY_HIGH / HIGH notification fired

All DB calls are synchronous (sqlite3) but exposed as async via
`asyncio.to_thread` so they don't block the event loop / GUI thread.
"""
from __future__ import annotations

import asyncio
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

DB_PATH = Path(__file__).resolve().parent.parent.parent / "data" / "xauusd_monitor.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

SCHEMA = """
CREATE TABLE IF NOT EXISTS news_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT UNIQUE,
    url_hash TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT,
    source TEXT NOT NULL,
    merged_sources TEXT DEFAULT '',
    category TEXT,
    published_at TEXT NOT NULL,
    fetched_at TEXT NOT NULL,
    importance TEXT,
    direction TEXT,
    confidence REAL,
    reason TEXT,
    affected_assets TEXT,
    expected_volatility TEXT,
    ai_status TEXT DEFAULT 'PENDING',
    notified INTEGER DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_news_url_hash ON news_items(url_hash);
CREATE INDEX IF NOT EXISTS idx_news_published ON news_items(published_at);
CREATE INDEX IF NOT EXISTS idx_news_importance ON news_items(importance);

CREATE TABLE IF NOT EXISTS source_status (
    source_name TEXT PRIMARY KEY,
    last_success_at TEXT,
    last_error TEXT,
    last_error_at TEXT,
    status TEXT DEFAULT 'UNKNOWN'
);

CREATE TABLE IF NOT EXISTS signals_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    news_id INTEGER,
    importance TEXT,
    direction TEXT,
    confidence REAL,
    title TEXT,
    fired_at TEXT NOT NULL,
    FOREIGN KEY(news_id) REFERENCES news_items(id)
);
"""


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with _connect() as conn:
        conn.executescript(SCHEMA)


# ---------------------------------------------------------------------------
# Sync implementations (run inside asyncio.to_thread by the public API below)
# ---------------------------------------------------------------------------

def _news_exists_sync(url_hash: str) -> Optional[int]:
    with _connect() as conn:
        row = conn.execute(
            "SELECT id FROM news_items WHERE url_hash = ?", (url_hash,)
        ).fetchone()
        return row["id"] if row else None


def _insert_news_sync(item: Dict[str, Any]) -> int:
    with _connect() as conn:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO news_items
                (url, url_hash, title, summary, source, merged_sources, category,
                 published_at, fetched_at, ai_status)
            VALUES (:url, :url_hash, :title, :summary, :source, :merged_sources,
                    :category, :published_at, :fetched_at, 'PENDING')
            """,
            item,
        )
        if cur.lastrowid:
            return cur.lastrowid
        row = conn.execute(
            "SELECT id FROM news_items WHERE url_hash = ?", (item["url_hash"],)
        ).fetchone()
        return row["id"] if row else -1


def _merge_source_sync(news_id: int, extra_source: str) -> None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT merged_sources FROM news_items WHERE id = ?", (news_id,)
        ).fetchone()
        if row is None:
            return
        existing = set(filter(None, (row["merged_sources"] or "").split("|")))
        existing.add(extra_source)
        conn.execute(
            "UPDATE news_items SET merged_sources = ? WHERE id = ?",
            ("|".join(sorted(existing)), news_id),
        )


def _update_ai_analysis_sync(news_id: int, analysis: Dict[str, Any]) -> None:
    with _connect() as conn:
        conn.execute(
            """
            UPDATE news_items SET
                importance = ?, direction = ?, confidence = ?, reason = ?,
                affected_assets = ?, expected_volatility = ?, ai_status = ?
            WHERE id = ?
            """,
            (
                analysis.get("importance"),
                analysis.get("direction"),
                analysis.get("confidence"),
                analysis.get("reason"),
                ",".join(analysis.get("affected_assets", [])),
                analysis.get("expected_volatility"),
                analysis.get("ai_status", "DONE"),
                news_id,
            ),
        )


def _mark_notified_sync(news_id: int) -> None:
    with _connect() as conn:
        conn.execute("UPDATE news_items SET notified = 1 WHERE id = ?", (news_id,))


def _record_signal_sync(news_id: int, importance: str, direction: str, confidence: float, title: str, fired_at: str) -> None:
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO signals_history (news_id, importance, direction, confidence, title, fired_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (news_id, importance, direction, confidence, title, fired_at),
        )


def _fetch_news_sync(
    limit: int = 200,
    importance: Optional[str] = None,
    direction: Optional[str] = None,
    source: Optional[str] = None,
    search: Optional[str] = None,
) -> List[Dict[str, Any]]:
    query = "SELECT * FROM news_items WHERE 1=1"
    params: List[Any] = []
    if importance:
        query += " AND importance = ?"
        params.append(importance)
    if direction:
        query += " AND direction = ?"
        params.append(direction)
    if source:
        query += " AND (source = ? OR merged_sources LIKE ?)"
        params.extend([source, f"%{source}%"])
    if search:
        query += " AND (title LIKE ? OR summary LIKE ?)"
        params.extend([f"%{search}%", f"%{search}%"])
    query += " ORDER BY published_at DESC LIMIT ?"
    params.append(limit)

    with _connect() as conn:
        rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]


def _update_source_status_sync(source_name: str, success: bool, error: Optional[str], timestamp: str) -> None:
    with _connect() as conn:
        if success:
            conn.execute(
                """
                INSERT INTO source_status (source_name, last_success_at, status)
                VALUES (?, ?, 'OK')
                ON CONFLICT(source_name) DO UPDATE SET last_success_at = excluded.last_success_at, status = 'OK'
                """,
                (source_name, timestamp),
            )
        else:
            conn.execute(
                """
                INSERT INTO source_status (source_name, last_error, last_error_at, status)
                VALUES (?, ?, ?, 'ERROR')
                ON CONFLICT(source_name) DO UPDATE SET last_error = excluded.last_error,
                    last_error_at = excluded.last_error_at, status = 'ERROR'
                """,
                (source_name, error, timestamp),
            )


def _fetch_source_status_sync() -> List[Dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM source_status ORDER BY source_name").fetchall()
        return [dict(row) for row in rows]


# ---------------------------------------------------------------------------
# Public async API
# ---------------------------------------------------------------------------

async def news_exists(url_hash: str) -> Optional[int]:
    return await asyncio.to_thread(_news_exists_sync, url_hash)


async def insert_news(item: Dict[str, Any]) -> int:
    return await asyncio.to_thread(_insert_news_sync, item)


async def merge_source(news_id: int, extra_source: str) -> None:
    await asyncio.to_thread(_merge_source_sync, news_id, extra_source)


async def update_ai_analysis(news_id: int, analysis: Dict[str, Any]) -> None:
    await asyncio.to_thread(_update_ai_analysis_sync, news_id, analysis)


async def mark_notified(news_id: int) -> None:
    await asyncio.to_thread(_mark_notified_sync, news_id)


async def record_signal(news_id: int, importance: str, direction: str, confidence: float, title: str, fired_at: str) -> None:
    await asyncio.to_thread(_record_signal_sync, news_id, importance, direction, confidence, title, fired_at)


async def fetch_news(
    limit: int = 200,
    importance: Optional[str] = None,
    direction: Optional[str] = None,
    source: Optional[str] = None,
    search: Optional[str] = None,
) -> List[Dict[str, Any]]:
    return await asyncio.to_thread(_fetch_news_sync, limit, importance, direction, source, search)


async def update_source_status(source_name: str, success: bool, error: Optional[str], timestamp: str) -> None:
    await asyncio.to_thread(_update_source_status_sync, source_name, success, error, timestamp)


async def fetch_source_status() -> List[Dict[str, Any]]:
    return await asyncio.to_thread(_fetch_source_status_sync)
