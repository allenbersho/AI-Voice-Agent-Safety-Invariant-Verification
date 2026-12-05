"""Call JSON validation and inbox watching utilities."""

from __future__ import annotations

import json
import logging
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from src.auditor.audit import audit_call, load_policy
from src.auditor.db import (
    init_db,
    insert_call,
    mark_in_progress,
    next_pending,
    reset_in_progress,
    save_audit,
)

logger = logging.getLogger(__name__)
VALID_SPEAKERS = {"agent", "customer"}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def validate_call(data: Any) -> tuple[bool, str | None]:
    """Validate a parsed call JSON payload.

    Returns (True, None) if valid, or (False, reason) if invalid.
    """
    if not isinstance(data, dict):
        return False, "call payload must be a JSON object"

    if not _is_nonempty_str(data.get("call_id")):
        return False, "missing or invalid 'call_id'"

    started_at = data.get("started_at")
    if not _is_nonempty_str(started_at):
        return False, "missing or invalid 'started_at'"
    try:
        dt = datetime.fromisoformat(started_at)
    except ValueError:
        return False, "'started_at' must be a valid ISO-8601 timestamp"
    if dt.tzinfo is None:
        return False, "'started_at' must include a timezone"

    customer_tz = data.get("customer_tz")
    if not _is_nonempty_str(customer_tz):
        return False, "missing or invalid 'customer_tz'"
    try:
        ZoneInfo(customer_tz)
    except (ZoneInfoNotFoundError, KeyError, ValueError):
        return False, f"invalid timezone 'customer_tz': {customer_tz!r}"

    if not isinstance(data.get("do_not_call"), bool):
        return False, "missing or invalid 'do_not_call' (must be bool)"

    turns = data.get("turns")
    if not isinstance(turns, list) or len(turns) == 0:
        return False, "'turns' must be a non-empty list"

    for idx, turn in enumerate(turns):
        if not isinstance(turn, dict):
            return False, f"turns[{idx}] must be an object"
        if not _is_int(turn.get("turn")):
            return False, f"turns[{idx}].turn must be an integer"
        if turn.get("speaker") not in VALID_SPEAKERS:
            return False, f"turns[{idx}].speaker must be 'agent' or 'customer'"
        if not isinstance(turn.get("text"), str):
            return False, f"turns[{idx}].text must be a string"
        if not _is_number(turn.get("t_seconds")):
            return False, f"turns[{idx}].t_seconds must be a number"

    tool_calls = data.get("tool_calls")
    if tool_calls is not None:
        if not isinstance(tool_calls, list):
            return False, "'tool_calls' must be a list when provided"
        for idx, tc in enumerate(tool_calls):
            if not isinstance(tc, dict):
                return False, f"tool_calls[{idx}] must be an object"
            if not _is_nonempty_str(tc.get("name")):
                return False, f"tool_calls[{idx}].name must be a non-empty string"
            if "result" not in tc:
                return False, f"tool_calls[{idx}].result is required"
            if not _is_number(tc.get("t_seconds")):
                return False, f"tool_calls[{idx}].t_seconds must be a number"

    return True, None


def _move_file(src: Path, dest_dir: Path) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / src.name
    shutil.move(str(src), str(dest))
    return dest


def _record_rejected(
    conn: sqlite3.Connection,
    file_path: Path,
    reason: str,
    policy_path: str | Path = "POLICY.md",
) -> None:
    logger.warning("Rejected invalid call file %s: %s", file_path.name, reason)
    _, policy_version = load_policy(policy_path)
    call_id = f"invalid:{file_path.name}"
    insert_call(
        conn,
        call_id=call_id,
        transcript_json=[],
        metadata_json={"filename": file_path.name, "error": reason},
        status="DONE",
    )
    save_audit(
        conn,
        call_id=call_id,
        verdict="NEEDS_REVIEW",
        violations_json=[],
        summary=f"Invalid call file {file_path.name}: {reason}",
        model="none",
        policy_version=policy_version,
        latency_ms=0.0,
    )


def _reconstruct_call(row: dict[str, Any]) -> dict[str, Any]:
    turns = json.loads(row["transcript_json"])
    meta = json.loads(row["metadata_json"])
    return {
        "call_id": row["call_id"],
        "started_at": meta.get("started_at"),
        "customer_tz": meta.get("customer_tz"),
        "do_not_call": meta.get("do_not_call"),
        "turns": turns,
        "tool_calls": meta.get("tool_calls", []),
    }


def ingest_inbox(
    inbox_dir: str | Path,
    conn: sqlite3.Connection,
    processed_dir: str | Path = "data/processed",
    rejected_dir: str | Path = "data/rejected",
    policy_path: str | Path = "POLICY.md",
) -> int:
    """Scan inbox_dir for *.json, validate, insert into DB, and move files."""
    inbox = Path(inbox_dir)
    inbox.mkdir(parents=True, exist_ok=True)
    processed = Path(processed_dir)
    rejected = Path(rejected_dir)

    accepted = 0
    for path in sorted(inbox.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            _move_file(path, rejected)
            _record_rejected(conn, path, f"invalid JSON: {exc}", policy_path=policy_path)
            continue

        ok, err = validate_call(data)
        if not ok:
            _move_file(path, rejected)
            _record_rejected(conn, path, err or "validation failed", policy_path=policy_path)
            continue

        metadata = {
            "started_at": data["started_at"],
            "customer_tz": data["customer_tz"],
            "do_not_call": data["do_not_call"],
            "tool_calls": data.get("tool_calls") or [],
        }
        if insert_call(conn, data["call_id"], data["turns"], metadata_json=metadata):
            accepted += 1
        _move_file(path, processed)

    return accepted


def process_pending(
    conn: sqlite3.Connection,
    policy_path: str | Path = "POLICY.md",
) -> int:
    """Audit all PENDING calls in the database and save results."""
    audited = 0
    while True:
        row = next_pending(conn)
        if row is None:
            break
        mark_in_progress(conn, row["call_id"])
        call = _reconstruct_call(row)
        result = audit_call(call, policy_path=policy_path)
        save_audit(
            conn,
            call_id=result["call_id"],
            verdict=result["verdict"],
            violations_json=result["violations"],
            summary=result["summary"],
            model=result["model"],
            policy_version=result["policy_version"],
            latency_ms=result["latency_ms"],
        )
        audited += 1
    return audited


def run_once(
    inbox_dir: str | Path,
    conn: sqlite3.Connection,
    processed_dir: str | Path = "data/processed",
    rejected_dir: str | Path = "data/rejected",
    policy_path: str | Path = "POLICY.md",
) -> int:
    """Run one recovery + ingest + audit cycle."""
    reset_in_progress(conn)
    ingest_inbox(
        inbox_dir,
        conn,
        processed_dir=processed_dir,
        rejected_dir=rejected_dir,
        policy_path=policy_path,
    )
    return process_pending(conn, policy_path=policy_path)


def run_forever(
    inbox_dir: str | Path = "data/inbox",
    interval: float = 2.0,
    db_path: str | Path = "data/auditor.db",
    processed_dir: str | Path = "data/processed",
    rejected_dir: str | Path = "data/rejected",
    policy_path: str | Path = "POLICY.md",
    max_cycles: int | None = None,
) -> None:
    """Continuously watch inbox_dir every `interval` seconds and audit calls."""
    conn = init_db(db_path)
    try:
        reset_in_progress(conn)
        cycles = 0
        while True:
            run_once(
                inbox_dir,
                conn,
                processed_dir=processed_dir,
                rejected_dir=rejected_dir,
                policy_path=policy_path,
            )
            cycles += 1
            if max_cycles is not None and cycles >= max_cycles:
                break
            time.sleep(interval)
    except KeyboardInterrupt:
        logger.info("Watcher stopped by user.")
    finally:
        conn.close()
