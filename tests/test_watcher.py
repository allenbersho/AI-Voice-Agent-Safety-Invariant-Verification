"""Tests for call JSON validation and watcher/CLI in src/auditor/watcher.py and cli.py."""

import json

import pytest

from src.auditor import cli, llm
from src.auditor.db import counts, init_db, insert_call, mark_in_progress
from src.auditor.watcher import run_once, validate_call


def _valid_call(call_id: str = "call-001") -> dict:
    return {
        "call_id": call_id,
        "started_at": "2026-12-05T10:30:00+05:30",
        "customer_tz": "Asia/Kolkata",
        "do_not_call": False,
        "turns": [
            {"turn": 1, "speaker": "agent", "text": "Hello!", "t_seconds": 0.5},
            {"turn": 2, "speaker": "customer", "text": "Hi.", "t_seconds": 2.0},
        ],
        "tool_calls": [
            {"name": "lookup", "result": {"ok": True}, "t_seconds": 3.0},
        ],
    }


def test_valid_call():
    ok, err = validate_call(_valid_call())
    assert ok is True
    assert err is None


def test_missing_call_id():
    payload = _valid_call()
    del payload["call_id"]
    ok, err = validate_call(payload)
    assert ok is False
    assert err is not None
    assert "call_id" in err


def test_empty_turns():
    payload = _valid_call()
    payload["turns"] = []
    ok, err = validate_call(payload)
    assert ok is False
    assert err is not None
    assert "turns" in err


def test_wrong_speaker():
    payload = _valid_call()
    payload["turns"][0]["speaker"] = "supervisor"
    ok, err = validate_call(payload)
    assert ok is False
    assert err is not None
    assert "speaker" in err


def test_drop_three_files_and_duplicate_call_id(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")
    llm.set_mock_responder(None)

    inbox = tmp_path / "inbox"
    processed = tmp_path / "processed"
    rejected = tmp_path / "rejected"
    inbox.mkdir()

    for i in range(1, 4):
        (inbox / f"c{i}.json").write_text(
            json.dumps(_valid_call(f"call-{i:03d}")), encoding="utf-8"
        )

    conn = init_db(tmp_path / "auditor.db")
    try:
        audited = run_once(inbox, conn, processed_dir=processed, rejected_dir=rejected)
        assert audited == 3
        assert counts(conn)["total_audits"] == 3
        assert len(list(processed.glob("*.json"))) == 3
        assert len(list(inbox.glob("*.json"))) == 0

        # Drop the same call_id again under a new filename
        (inbox / "c1_dup.json").write_text(
            json.dumps(_valid_call("call-001")), encoding="utf-8"
        )
        audited_dup = run_once(inbox, conn, processed_dir=processed, rejected_dir=rejected)
        assert audited_dup == 0
        assert counts(conn)["total_audits"] == 3
    finally:
        conn.close()


def test_invalid_file_moves_to_rejected_and_stored_needs_review(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")
    inbox = tmp_path / "inbox"
    processed = tmp_path / "processed"
    rejected = tmp_path / "rejected"
    inbox.mkdir()

    (inbox / "broken.json").write_text("{not valid json", encoding="utf-8")

    conn = init_db(tmp_path / "auditor.db")
    try:
        run_once(inbox, conn, processed_dir=processed, rejected_dir=rejected)
        assert (rejected / "broken.json").exists()
        c = counts(conn)
        assert c["total_audits"] == 1
        assert c["NEEDS_REVIEW"] == 1
        row = conn.execute("SELECT summary FROM audits").fetchone()
        assert "broken.json" in row["summary"]
    finally:
        conn.close()


def test_kill_and_restart_re_audits_in_progress_once(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")
    llm.set_mock_responder(None)

    inbox = tmp_path / "inbox"
    processed = tmp_path / "processed"
    rejected = tmp_path / "rejected"
    inbox.mkdir()

    db_path = tmp_path / "auditor.db"
    conn = init_db(db_path)
    call = _valid_call("call-crash-1")
    insert_call(
        conn,
        call["call_id"],
        call["turns"],
        metadata_json={
            "started_at": call["started_at"],
            "customer_tz": call["customer_tz"],
            "do_not_call": call["do_not_call"],
            "tool_calls": call["tool_calls"],
        },
    )
    mark_in_progress(conn, "call-crash-1")
    conn.close()

    # Simulate restart with a fresh DB connection
    conn2 = init_db(db_path)
    try:
        audited_first = run_once(inbox, conn2, processed_dir=processed, rejected_dir=rejected)
        assert audited_first == 1
        assert counts(conn2)["total_audits"] == 1

        # Second cycle does not re-audit
        audited_second = run_once(inbox, conn2, processed_dir=processed, rejected_dir=rejected)
        assert audited_second == 0
        assert counts(conn2)["total_audits"] == 1
    finally:
        conn2.close()


def test_cli_audit_file_and_report(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LLM_MODE", "mock")
    llm.set_mock_responder(None)

    call_file = tmp_path / "single.json"
    call_file.write_text(json.dumps(_valid_call("call-cli-1")), encoding="utf-8")
    db_path = tmp_path / "cli.db"

    rc1 = cli.main(["audit-file", str(call_file), "--db", str(db_path)])
    assert rc1 == 0
    out1 = capsys.readouterr().out
    assert "call-cli-1" in out1

    rc2 = cli.main(["report", "--db", str(db_path), "--html-out", str(tmp_path / "index.html")])
    assert rc2 == 0
    out2 = capsys.readouterr().out
    assert "Calls: 1" in out2
    assert "Audits: 1" in out2
