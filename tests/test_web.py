"""Tests for the FastAPI web backend and live upload endpoints."""

import json

import pytest
from fastapi.testclient import TestClient

from src.auditor import llm
from src.auditor.web import create_app


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")
    llm.set_mock_responder(None)
    app = create_app(
        db_path=tmp_path / "web.db",
        processed_dir=tmp_path / "processed",
        rejected_dir=tmp_path / "rejected",
    )
    return TestClient(app)


def _valid_call_bytes(call_id: str = "web-001") -> bytes:
    return json.dumps(
        {
            "call_id": call_id,
            "started_at": "2026-12-05T10:30:00+05:30",
            "customer_tz": "Asia/Kolkata",
            "do_not_call": False,
            "turns": [
                {"turn": 1, "speaker": "agent", "text": "Hello, AI assistant, recorded.", "t_seconds": 1.0},
                {"turn": 2, "speaker": "customer", "text": "Hi.", "t_seconds": 2.0},
            ],
        }
    ).encode("utf-8")


def test_index_and_dashboard_empty(client):
    r_index = client.get("/")
    assert r_index.status_code == 200
    assert "Voice-Agent Compliance Auditor" in r_index.text

    r_dash = client.get("/api/dashboard")
    assert r_dash.status_code == 200
    data = r_dash.json()
    assert data["counts"]["total_audits"] == 0


def test_upload_valid_duplicate_invalid_and_clear(client):
    # 1. Upload valid call -> audited and dashboard updated
    r1 = client.post(
        "/api/upload",
        files={"file": ("call1.json", _valid_call_bytes("web-001"), "application/json")},
    )
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["status"] == "audited"
    assert body1["audit"]["verdict"] == "PASS"
    assert body1["dashboard"]["counts"]["total_audits"] == 1
    assert body1["dashboard"]["counts"]["PASS"] == 1

    # 2. Upload same call_id again -> duplicate ignored
    r2 = client.post(
        "/api/upload",
        files={"file": ("call1_dup.json", _valid_call_bytes("web-001"), "application/json")},
    )
    assert r2.status_code == 200
    body2 = r2.json()
    assert body2["status"] == "duplicate"
    assert body2["dashboard"]["counts"]["total_audits"] == 1

    # 3. Upload invalid JSON -> rejected and recorded as NEEDS_REVIEW
    r3 = client.post(
        "/api/upload",
        files={"file": ("broken.json", b"{not valid json", "application/json")},
    )
    assert r3.status_code == 200
    body3 = r3.json()
    assert body3["status"] == "rejected"
    assert body3["dashboard"]["counts"]["NEEDS_REVIEW"] == 1
    assert body3["dashboard"]["counts"]["total_audits"] == 2

    # 4. Clear audits -> back to 0
    r4 = client.delete("/api/audits")
    assert r4.status_code == 200
    assert r4.json()["dashboard"]["counts"]["total_audits"] == 0
