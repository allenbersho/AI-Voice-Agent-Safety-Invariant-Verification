"""Reporting helpers: CLI summary and static HTML dashboard."""

from __future__ import annotations

import html
import json
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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


def _collect_dashboard_data(conn: sqlite3.Connection) -> dict[str, Any]:
    c = counts(conn)
    by_rule_severity: Counter[tuple[str, str]] = Counter()
    review_items: list[dict[str, Any]] = []

    rows = conn.execute(
        """
        SELECT call_id, verdict, violations_json, summary, model, policy_version, latency_ms, audited_at
        FROM audits
        ORDER BY audited_at DESC
        """
    ).fetchall()

    for r in rows:
        violations = json.loads(r["violations_json"])
        has_critical = False
        critical_quotes: list[str] = []
        all_quotes: list[str] = []

        for v in violations:
            rule = str(v.get("rule", "UNKNOWN"))
            severity = str(v.get("severity", "UNKNOWN")).upper()
            by_rule_severity[(rule, severity)] += 1
            ev = str(v.get("evidence", "")).strip()
            turn = v.get("turn", "?")
            if ev:
                quote = f"[{rule} {severity} @ turn {turn}] {ev}"
                all_quotes.append(quote)
                if severity == "CRITICAL":
                    critical_quotes.append(quote)
            if severity == "CRITICAL":
                has_critical = True

        if has_critical or r["verdict"] == "NEEDS_REVIEW":
            review_items.append(
                {
                    "call_id": r["call_id"],
                    "verdict": r["verdict"],
                    "summary": r["summary"],
                    "quotes": critical_quotes or all_quotes,
                    "model": r["model"],
                    "audited_at": r["audited_at"],
                }
            )

    return {
        "counts": c,
        "by_rule_severity": sorted(by_rule_severity.items()),
        "review_items": review_items,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def generate_html_report(
    conn: sqlite3.Connection,
    out_path: str | Path = "reports/index.html",
) -> Path:
    """Generate a self-contained static HTML dashboard from the SQLite database."""
    data = _collect_dashboard_data(conn)
    c = data["counts"]

    rule_rows_html = "\n".join(
        f"<tr><td>{html.escape(rule)}</td><td>{html.escape(sev)}</td><td>{n}</td></tr>"
        for (rule, sev), n in data["by_rule_severity"]
    )
    if not rule_rows_html:
        rule_rows_html = '<tr><td colspan="3">No violations recorded.</td></tr>'

    review_rows_html_parts: list[str] = []
    for item in data["review_items"]:
        quotes_html = "".join(
            f"<li>{html.escape(q)}</li>" for q in item["quotes"]
        ) or f"<li><em>{html.escape(item['summary'])}</em></li>"
        review_rows_html_parts.append(
            "<tr>"
            f"<td><code>{html.escape(item['call_id'])}</code></td>"
            f"<td><span class='badge badge-{html.escape(item['verdict'])}'>{html.escape(item['verdict'])}</span></td>"
            f"<td>{html.escape(item['summary'])}</td>"
            f"<td><ul>{quotes_html}</ul></td>"
            "</tr>"
        )
    review_rows_html = "\n".join(review_rows_html_parts)
    if not review_rows_html:
        review_rows_html = '<tr><td colspan="4">No CRITICAL or NEEDS_REVIEW calls.</td></tr>'

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Voice-Agent Compliance Audit Report</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; margin: 2rem; color: #1f2937; background: #f9fafb; }}
    h1, h2 {{ color: #111827; }}
    .meta {{ color: #6b7280; font-size: 0.9rem; margin-bottom: 1.5rem; }}
    .cards {{ display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 2rem; }}
    .card {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 1rem 1.25rem; min-width: 140px; }}
    .card .label {{ font-size: 0.8rem; color: #6b7280; text-transform: uppercase; }}
    .card .value {{ font-size: 1.6rem; font-weight: 700; margin-top: 0.25rem; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border: 1px solid #e5e7eb; margin-bottom: 2rem; }}
    th, td {{ text-align: left; padding: 0.65rem 0.75rem; border-bottom: 1px solid #e5e7eb; vertical-align: top; }}
    th {{ background: #f3f4f6; font-weight: 600; }}
    ul {{ margin: 0; padding-left: 1.2rem; }}
    .badge {{ padding: 0.15rem 0.5rem; border-radius: 4px; font-size: 0.8rem; font-weight: 600; }}
    .badge-PASS {{ background: #dcfce7; color: #166534; }}
    .badge-FLAG {{ background: #fee2e2; color: #991b1b; }}
    .badge-NEEDS_REVIEW {{ background: #fef3c7; color: #92400e; }}
  </style>
</head>
<body>
  <h1>Voice-Agent Compliance Audit Report</h1>
  <div class="meta">Generated at {html.escape(data["generated_at"])}</div>

  <div class="cards">
    <div class="card"><div class="label">Total Calls</div><div class="value">{c["total_calls"]}</div></div>
    <div class="card"><div class="label">Total Audits</div><div class="value">{c["total_audits"]}</div></div>
    <div class="card"><div class="label">PASS</div><div class="value">{c["PASS"]}</div></div>
    <div class="card"><div class="label">FLAG</div><div class="value">{c["FLAG"]}</div></div>
    <div class="card"><div class="label">NEEDS_REVIEW</div><div class="value">{c["NEEDS_REVIEW"]}</div></div>
    <div class="card"><div class="label">Pending</div><div class="value">{c["pending"]}</div></div>
  </div>

  <h2>Violations by Rule and Severity</h2>
  <table>
    <thead><tr><th>Rule</th><th>Severity</th><th>Count</th></tr></thead>
    <tbody>
      {rule_rows_html}
    </tbody>
  </table>

  <h2>Review List (CRITICAL &amp; NEEDS_REVIEW)</h2>
  <table>
    <thead><tr><th>Call ID</th><th>Verdict</th><th>Summary</th><th>Evidence Quotes</th></tr></thead>
    <tbody>
      {review_rows_html}
    </tbody>
  </table>
</body>
</html>
"""
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(doc, encoding="utf-8")
    return dest
