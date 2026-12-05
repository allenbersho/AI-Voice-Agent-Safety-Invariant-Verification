"""Reporting helpers for audited calls."""

from __future__ import annotations

import json
import sqlite3

from src.auditor.db import counts


def format_report(conn: sqlite3.Connection) -> str:
    """Return a plain-text summary report of audit counts and flagged/review calls."""
    c = counts(conn)
    lines = [
        f"Calls: {c['total_calls']} (pending={c['pending']}, done={c['done']})",
        (
            f"Audits: {c['total_audits']} "
            f"(PASS={c['PASS']}, FLAG={c['FLAG']}, NEEDS_REVIEW={c['NEEDS_REVIEW']})"
        ),
    ]
    rows = conn.execute(
        """
        SELECT call_id, verdict, violations_json, summary
        FROM audits
        WHERE verdict IN ('FLAG', 'NEEDS_REVIEW')
        ORDER BY audited_at DESC
        """
    ).fetchall()
    if rows:
        lines.append("")
        lines.append("Review / Flagged Calls:")
        for r in rows:
            violations = json.loads(r["violations_json"])
            rules = ", ".join(v.get("rule", "?") for v in violations) or "-"
            lines.append(f"- {r['call_id']} [{r['verdict']}] rules=[{rules}]: {r['summary']}")
    return "\n".join(lines)
