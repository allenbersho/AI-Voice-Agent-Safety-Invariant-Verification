"""Tests for call JSON validation in src/auditor/watcher.py."""

from src.auditor.watcher import validate_call


def _valid_call() -> dict:
    return {
        "call_id": "call-001",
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
