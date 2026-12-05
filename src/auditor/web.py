"""FastAPI web backend for live JSON upload and compliance dashboard."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from src.auditor.audit import audit_call
from src.auditor.db import init_db, insert_call, mark_in_progress, save_audit
from src.auditor.report import _collect_dashboard_data
from src.auditor.watcher import _record_rejected, validate_call

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _build_dashboard(db_path: str | Path) -> dict[str, Any]:
    conn = init_db(db_path)
    try:
        data = _collect_dashboard_data(conn)
        recent_rows = conn.execute(
            """
            SELECT call_id, verdict, summary, model, policy_version, latency_ms, audited_at
            FROM audits
            ORDER BY audited_at DESC
            LIMIT 100
            """
        ).fetchall()
        return {
            "counts": data["counts"],
            "by_rule_severity": [
                {"rule": rule, "severity": sev, "count": count}
                for (rule, sev), count in data["by_rule_severity"]
            ],
            "review_items": data["review_items"],
            "recent_audits": [dict(r) for r in recent_rows],
            "generated_at": data["generated_at"],
        }
    finally:
        conn.close()


def create_app(
    db_path: str | Path | None = None,
    policy_path: str | Path = "POLICY.md",
    processed_dir: str | Path = "data/processed",
    rejected_dir: str | Path = "data/rejected",
) -> FastAPI:
    """Create and configure the FastAPI application."""
    resolved_db = Path(db_path or os.getenv("AUDITOR_DB", "data/auditor.db"))
    resolved_policy = Path(policy_path)
    resolved_processed = Path(processed_dir)
    resolved_rejected = Path(rejected_dir)

    application = FastAPI(title="Voice-Agent Compliance Auditor")
    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @application.get("/")
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @application.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/api/dashboard")
    def get_dashboard() -> dict[str, Any]:
        return _build_dashboard(resolved_db)

    @application.post("/api/upload")
    async def upload_call(file: UploadFile = File(...)) -> dict[str, Any]:
        raw_bytes = await file.read()
        filename = Path(file.filename or "upload.json").name

        try:
            data = json.loads(raw_bytes.decode("utf-8"))
        except Exception as exc:
            resolved_rejected.mkdir(parents=True, exist_ok=True)
            rejected_path = resolved_rejected / filename
            rejected_path.write_bytes(raw_bytes)
            conn = init_db(resolved_db)
            try:
                _record_rejected(conn, rejected_path, f"invalid JSON: {exc}", policy_path=resolved_policy)
            finally:
                conn.close()
            return {
                "status": "rejected",
                "reason": f"invalid JSON: {exc}",
                "dashboard": _build_dashboard(resolved_db),
            }

        ok, err = validate_call(data)
        if not ok:
            resolved_rejected.mkdir(parents=True, exist_ok=True)
            rejected_path = resolved_rejected / filename
            rejected_path.write_bytes(raw_bytes)
            conn = init_db(resolved_db)
            try:
                _record_rejected(conn, rejected_path, err or "validation failed", policy_path=resolved_policy)
            finally:
                conn.close()
            return {
                "status": "rejected",
                "reason": err or "validation failed",
                "dashboard": _build_dashboard(resolved_db),
            }

        metadata = {
            "started_at": data["started_at"],
            "customer_tz": data["customer_tz"],
            "do_not_call": data["do_not_call"],
            "tool_calls": data.get("tool_calls") or [],
        }

        conn = init_db(resolved_db)
        try:
            inserted = insert_call(conn, data["call_id"], data["turns"], metadata_json=metadata)
            if not inserted:
                return {
                    "status": "duplicate",
                    "call_id": data["call_id"],
                    "dashboard": _build_dashboard(resolved_db),
                }

            mark_in_progress(conn, data["call_id"])
            result = audit_call(data, policy_path=resolved_policy)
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
        finally:
            conn.close()

        resolved_processed.mkdir(parents=True, exist_ok=True)
        (resolved_processed / filename).write_bytes(raw_bytes)

        return {
            "status": "audited",
            "audit": result,
            "dashboard": _build_dashboard(resolved_db),
        }

    @application.delete("/api/audits")
    def clear_audits() -> dict[str, Any]:
        conn = init_db(resolved_db)
        try:
            conn.execute("DELETE FROM audits")
            conn.execute("DELETE FROM calls")
            conn.commit()
        finally:
            conn.close()
        return {
            "status": "cleared",
            "dashboard": _build_dashboard(resolved_db),
        }

    return application


app = create_app()
