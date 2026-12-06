"""Tests for src/auditor/db.py."""

import pytest

from src.auditor.db import counts, init_db, insert_call, next_pending, save_audit


@pytest.fixture()
def conn(tmp_path):
    db_file = tmp_path / "test.db"
    connection = init_db(db_file)
    yield connection
    connection.close()


def test_duplicate_call_id_stays_one_row(conn):
    first = insert_call(conn, "call-001", [{"speaker": "agent", "text": "hello"}])
    second = insert_call(conn, "call-001", [{"speaker": "agent", "text": "changed"}])

    assert first is True
    assert second is False

    row_count = conn.execute("SELECT COUNT(*) FROM calls").fetchone()[0]
    assert row_count == 1
    assert counts(conn)["total_calls"] == 1
    assert counts(conn)["pending"] == 1


def test_save_audit_twice_stays_one_row(conn):
    insert_call(conn, "call-002", [{"speaker": "agent", "text": "hi"}])

    first = save_audit(
        conn,
        call_id="call-002",
        verdict="PASS",
        violations_json=[],
        summary="Clean call",
        model="llama3.1:8b",
        policy_version="v1",
        latency_ms=120.5,
    )
    second = save_audit(
        conn,
        call_id="call-002",
        verdict="FAIL",
        violations_json=[{"rule": "R1"}],
        summary="Should be ignored",
        model="llama3.1:8b",
        policy_version="v1",
        latency_ms=200.0,
    )

    assert first is True
    assert second is False

    row_count = conn.execute("SELECT COUNT(*) FROM audits").fetchone()[0]
    assert row_count == 1

    saved_verdict = conn.execute(
        "SELECT verdict FROM audits WHERE call_id = ?", ("call-002",)
    ).fetchone()[0]
    assert saved_verdict == "PASS"

    c = counts(conn)
    assert c["total_audits"] == 1
    assert c["PASS"] == 1
    assert c["FAIL"] == 0
    assert c["done"] == 1
    assert c["pending"] == 0


def test_next_pending_and_counts(conn):
    assert next_pending(conn) is None

    insert_call(conn, "call-a", "[]", received_at="2026-01-01T00:00:01+00:00")
    insert_call(conn, "call-b", "[]", received_at="2026-01-01T00:00:02+00:00")

    pending = next_pending(conn)
    assert pending is not None
    assert pending["call_id"] == "call-a"

    save_audit(
        conn,
        call_id="call-a",
        verdict="NEEDS_REVIEW",
        violations_json=[],
        summary="Timed out",
        model="llama3.1:8b",
        policy_version="v1",
        latency_ms=60000.0,
    )

    pending_next = next_pending(conn)
    assert pending_next is not None
    assert pending_next["call_id"] == "call-b"

    c = counts(conn)
    assert c["total_calls"] == 2
    assert c["pending"] == 1
    assert c["done"] == 1
    assert c["NEEDS_REVIEW"] == 1
