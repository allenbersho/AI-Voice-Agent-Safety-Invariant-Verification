"""SQLite persistence layer for call transcripts and audit verdicts."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _to_json(value: Any, default: str) -> str:
    if value is None:
        return default
    if isinstance(value, str):
        return value
    return json.dumps(value)


def init_db(db_path: str | Path) -> sqlite3.Connection:
    """Open SQLite connection, create tables if missing, and return connection."""
    path_str = str(db_path)
    if path_str != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path_str)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS calls (
            call_id TEXT PRIMARY KEY,
            received_at TEXT NOT NULL,
            transcript_json TEXT NOT NULL,
            metadata_json TEXT NOT NULL,
            status TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS audits (
            call_id TEXT PRIMARY KEY,
            verdict TEXT NOT NULL,
            violations_json TEXT NOT NULL,
            summary TEXT NOT NULL,
            model TEXT NOT NULL,
            policy_version TEXT NOT NULL,
            latency_ms REAL NOT NULL,
            audited_at TEXT NOT NULL
        );
        """
    )
    conn.commit()
    return conn


def insert_call(
    conn: sqlite3.Connection,
    call_id: str,
    transcript_json: Any,
    metadata_json: Any = None,
    received_at: str | None = None,
    status: str = "PENDING",
) -> bool:
    """Insert a call if call_id is new. Returns True if inserted, False if duplicate."""
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO calls (
            call_id, received_at, transcript_json, metadata_json, status
        ) VALUES (?, ?, ?, ?, ?)
        """,
        (
            call_id,
            received_at or _utc_now(),
            _to_json(transcript_json, "[]"),
            _to_json(metadata_json, "{}"),
            status,
        ),
    )
    conn.commit()
    return cur.rowcount > 0


def next_pending(conn: sqlite3.Connection) -> dict[str, Any] | None:
    """Return the oldest PENDING call as a dict, or None if none are pending."""
    row = conn.execute(
        """
        SELECT call_id, received_at, transcript_json, metadata_json, status
        FROM calls
        WHERE status = 'PENDING'
        ORDER BY received_at ASC, rowid ASC
        LIMIT 1
        """
    ).fetchone()
    return dict(row) if row is not None else None


def mark_in_progress(conn: sqlite3.Connection, call_id: str) -> None:
    """Mark a PENDING call as IN_PROGRESS before auditing."""
    conn.execute(
        "UPDATE calls SET status = 'IN_PROGRESS' WHERE call_id = ? AND status = 'PENDING'",
        (call_id,),
    )
    conn.commit()


def reset_in_progress(conn: sqlite3.Connection) -> int:
    """Recover calls left IN_PROGRESS after a crash/restart.

    Calls that already have an audit row are marked DONE; others are reset to PENDING.
    Returns the number of calls reset to PENDING.
    """
    conn.execute(
        """
        UPDATE calls
        SET status = 'DONE'
        WHERE status = 'IN_PROGRESS'
          AND call_id IN (SELECT call_id FROM audits)
        """
    )
    cur = conn.execute(
        "UPDATE calls SET status = 'PENDING' WHERE status = 'IN_PROGRESS'"
    )
    conn.commit()
    return cur.rowcount


def save_audit(
    conn: sqlite3.Connection,
    call_id: str,
    verdict: str,
    violations_json: Any,
    summary: str,
    model: str,
    policy_version: str,
    latency_ms: float,
    audited_at: str | None = None,
) -> bool:
    """Insert an audit result once per call_id and mark the call DONE.

    Returns True if the audit row was inserted, False if call_id already existed.
    """
    cur = conn.execute(
        """
        INSERT OR IGNORE INTO audits (
            call_id, verdict, violations_json, summary,
            model, policy_version, latency_ms, audited_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            call_id,
            verdict,
            _to_json(violations_json, "[]"),
            summary,
            model,
            policy_version,
            latency_ms,
            audited_at or _utc_now(),
        ),
    )
    conn.execute(
        "UPDATE calls SET status = 'DONE' WHERE call_id = ?",
        (call_id,),
    )
    conn.commit()
    return cur.rowcount > 0


def counts(conn: sqlite3.Connection) -> dict[str, int]:
    """Return aggregate counts for calls and audits."""
    result: dict[str, int] = {
        "total_calls": 0,
        "pending": 0,
        "done": 0,
        "total_audits": 0,
        "PASS": 0,
        "FLAG": 0,
        "FAIL": 0,
        "NEEDS_REVIEW": 0,
    }

    for row in conn.execute("SELECT status, COUNT(*) AS n FROM calls GROUP BY status"):
        status = row["status"]
        n = int(row["n"])
        result["total_calls"] += n
        if status == "PENDING":
            result["pending"] += n
        elif status == "DONE":
            result["done"] += n

    for row in conn.execute("SELECT verdict, COUNT(*) AS n FROM audits GROUP BY verdict"):
        verdict = row["verdict"]
        n = int(row["n"])
        result["total_audits"] += n
        result[verdict] = result.get(verdict, 0) + n

    return result
