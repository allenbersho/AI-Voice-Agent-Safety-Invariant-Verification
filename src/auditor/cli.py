"""Command-line interface for the voice-agent auditor."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from src.auditor.audit import audit_call
from src.auditor.db import init_db, insert_call, save_audit
from src.auditor.report import format_report, generate_html_report
from src.auditor.watcher import run_forever, validate_call


def cmd_watch(args: argparse.Namespace) -> int:
    run_forever(
        inbox_dir=args.inbox,
        interval=args.interval,
        db_path=args.db,
        policy_path=args.policy,
    )
    return 0


def cmd_audit_file(args: argparse.Namespace) -> int:
    path = Path(args.path)
    data = json.loads(path.read_text(encoding="utf-8"))
    ok, err = validate_call(data)
    if not ok:
        print(f"Invalid call file {path}: {err}", file=sys.stderr)
        return 1

    conn = init_db(args.db)
    try:
        metadata = {
            "started_at": data["started_at"],
            "customer_tz": data["customer_tz"],
            "do_not_call": data["do_not_call"],
            "tool_calls": data.get("tool_calls") or [],
        }
        insert_call(conn, data["call_id"], data["turns"], metadata_json=metadata)
        result = audit_call(data, policy_path=args.policy)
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
        print(json.dumps(result, indent=2))
    finally:
        conn.close()
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    conn = init_db(args.db)
    try:
        print(format_report(conn))
        out = generate_html_report(conn, out_path=args.html_out)
        print(f"HTML report written to {out}")
    finally:
        conn.close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AI Voice-Agent Compliance Auditor")
    sub = parser.add_subparsers(dest="command", required=True)

    p_watch = sub.add_parser("watch", help="Continuously watch inbox for new call JSONs")
    p_watch.add_argument("--inbox", default="data/inbox")
    p_watch.add_argument("--db", default="data/auditor.db")
    p_watch.add_argument("--interval", type=float, default=2.0)
    p_watch.add_argument("--policy", default="POLICY.md")
    p_watch.set_defaults(func=cmd_watch)

    p_audit = sub.add_parser("audit-file", help="Audit a single call JSON file")
    p_audit.add_argument("path", help="Path to call JSON file")
    p_audit.add_argument("--db", default="data/auditor.db")
    p_audit.add_argument("--policy", default="POLICY.md")
    p_audit.set_defaults(func=cmd_audit_file)

    p_report = sub.add_parser("report", help="Print audit summary report and write HTML")
    p_report.add_argument("--db", default="data/auditor.db")
    p_report.add_argument("--html-out", default="reports/index.html")
    p_report.set_defaults(func=cmd_report)

    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
