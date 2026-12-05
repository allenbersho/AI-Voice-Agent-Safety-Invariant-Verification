"""Command-line interface for the voice-agent auditor."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

from src.auditor import llm
from src.auditor.audit import audit_call
from src.auditor.db import init_db, insert_call, save_audit
from src.auditor.report import format_report, generate_html_report
from src.auditor.watcher import process_pending, run_forever, validate_call
from src.tools.evaluate import evaluate_folder, format_metrics_table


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


def cmd_run(args: argparse.Namespace) -> int:
    if not llm.is_mock_mode() and not llm.get_groq_api_key() and not llm.is_ollama_reachable():
        print(
            f"WARNING: Ollama is unreachable at {llm.get_ollama_url()} and GROQ_API_KEY is unset; "
            "falling back to MOCK mode (test double).",
            file=sys.stderr,
        )
        os.environ["LLM_MODE"] = "mock"

    conn = init_db(args.db)
    try:
        samples_path = Path(args.samples_dir)
        for path in sorted(samples_path.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            ok, err = validate_call(data)
            if not ok:
                print(f"Skipping invalid sample {path.name}: {err}", file=sys.stderr)
                continue
            metadata = {
                "started_at": data["started_at"],
                "customer_tz": data["customer_tz"],
                "do_not_call": data["do_not_call"],
                "tool_calls": data.get("tool_calls") or [],
            }
            insert_call(conn, data["call_id"], data["turns"], metadata_json=metadata)

        process_pending(conn, policy_path=args.policy)
        html_out = generate_html_report(conn, out_path=args.html_out)
    finally:
        conn.close()

    metrics = evaluate_folder(
        samples_dir=args.samples_dir,
        out_path=args.metrics_out,
        policy_path=args.policy,
    )
    print(format_metrics_table(metrics))
    print(f"Metrics written to {args.metrics_out}")
    print(f"HTML report written to {html_out}")
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    import uvicorn
    from src.auditor.web import create_app

    application = create_app(db_path=args.db, policy_path=args.policy)
    uvicorn.run(application, host=args.host, port=args.port)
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

    p_run = sub.add_parser("run", help="Init DB, audit test samples, and write reports")
    p_run.add_argument("--samples-dir", default="data/samples/test")
    p_run.add_argument("--db", default="data/auditor.db")
    p_run.add_argument("--metrics-out", default="reports/metrics.json")
    p_run.add_argument("--html-out", default="reports/index.html")
    p_run.add_argument("--policy", default="POLICY.md")
    p_run.set_defaults(func=cmd_run)

    p_serve = sub.add_parser("serve", help="Start FastAPI web dashboard and live upload API")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    p_serve.add_argument("--db", default="data/auditor.db")
    p_serve.add_argument("--policy", default="POLICY.md")
    p_serve.set_defaults(func=cmd_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
