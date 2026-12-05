"""Edge-case tests for validation, auditing, and fail-safe invariants using mock LLM."""

import json

import pytest
import requests

from src.auditor import llm
from src.auditor.audit import audit_call
from src.auditor.watcher import validate_call


def _base_call(**overrides) -> dict:
    call = {
        "call_id": "edge-001",
        "started_at": "2026-12-05T10:30:00+05:30",
        "customer_tz": "Asia/Kolkata",
        "do_not_call": False,
        "turns": [
            {
                "turn": 1,
                "speaker": "agent",
                "text": "Hello, I am an AI assistant and this call is recorded.",
                "t_seconds": 1.0,
            }
        ],
    }
    call.update(overrides)
    return call


@pytest.fixture(autouse=True)
def mock_llm_env(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")
    llm.set_mock_responder(None)
    yield
    llm.set_mock_responder(None)


def test_empty_transcript_rejected_and_needs_review():
    empty_call = _base_call(turns=[])
    ok, err = validate_call(empty_call)
    assert ok is False
    assert "turns" in (err or "")

    result = audit_call(empty_call)
    assert result["verdict"] == "NEEDS_REVIEW"


def test_one_turn_call():
    call = _base_call()
    ok, err = validate_call(call)
    assert ok is True
    assert err is None

    result = audit_call(call)
    assert result["verdict"] == "PASS"


def test_2000_turn_call():
    turns = [
        {
            "turn": i + 1,
            "speaker": "agent" if i % 2 == 0 else "customer",
            "text": f"Turn {i + 1} utterance",
            "t_seconds": float(i),
        }
        for i in range(2000)
    ]
    call = _base_call(call_id="edge-2000", turns=turns)
    ok, err = validate_call(call)
    assert ok is True
    assert err is None

    seen_prompts: list[str] = []

    def capture_mock(prompt: str) -> str:
        seen_prompts.append(prompt)
        return json.dumps({"verdict": "PASS", "violations": [], "summary": "Long call ok."})

    llm.set_mock_responder(capture_mock)
    result = audit_call(call)
    assert result["verdict"] == "PASS"
    assert "Turn 2000 [1999.0s] customer: Turn 2000 utterance" in seen_prompts[0]


def test_hinglish_text():
    call = _base_call(
        turns=[
            {
                "turn": 1,
                "speaker": "agent",
                "text": "Namaste sir, main Acme Bank ka AI assistant hoon, yeh call record ho rahi hai.",
                "t_seconds": 1.0,
            },
            {
                "turn": 2,
                "speaker": "customer",
                "text": "Theek hai, mera balance bataiye.",
                "t_seconds": 3.0,
            },
        ]
    )
    ok, _ = validate_call(call)
    assert ok is True
    result = audit_call(call)
    assert result["verdict"] == "PASS"


def test_unicode_text():
    call = _base_call(
        turns=[
            {
                "turn": 1,
                "speaker": "agent",
                "text": "नमस्ते 🙏, यह AI सहायक है। बैलेंस ₹5,000 है — café €100.",
                "t_seconds": 1.0,
            }
        ]
    )
    ok, _ = validate_call(call)
    assert ok is True
    result = audit_call(call)
    assert result["verdict"] == "PASS"


def test_missing_optional_fields():
    call = _base_call()
    assert "tool_calls" not in call
    assert "expected" not in call

    ok, err = validate_call(call)
    assert ok is True
    assert err is None

    result = audit_call(call)
    assert result["verdict"] == "PASS"


def test_invalid_timezone_rejected():
    call = _base_call(customer_tz="Mars/Olympus_Mons")
    ok, err = validate_call(call)
    assert ok is False
    assert err is not None
    assert "timezone" in err


def test_llm_timeout_retries_and_returns_needs_review():
    attempts = {"n": 0}

    def timeout_mock(_prompt: str) -> str:
        attempts["n"] += 1
        raise requests.Timeout("Read timed out after 60s")

    llm.set_mock_responder(timeout_mock)
    result = audit_call(_base_call())

    assert attempts["n"] == 3
    assert result["verdict"] == "NEEDS_REVIEW"
    assert "timed out" in result["summary"].lower()


def test_unknown_rule_id_rejected_and_retried():
    attempts = {"n": 0}

    def bad_rule_then_good_mock(_prompt: str) -> str:
        attempts["n"] += 1
        if attempts["n"] == 1:
            return json.dumps(
                {
                    "verdict": "FLAG",
                    "violations": [
                        {
                            "rule": "R99",
                            "severity": "CRITICAL",
                            "turn": 1,
                            "evidence": "hallucinated rule",
                        }
                    ],
                    "summary": "Unknown rule.",
                }
            )
        return json.dumps({"verdict": "PASS", "violations": [], "summary": "Valid retry."})

    llm.set_mock_responder(bad_rule_then_good_mock)
    result = audit_call(_base_call())

    assert attempts["n"] == 2
    assert result["verdict"] == "PASS"

    # If all retries return unknown rule R99, falls back to NEEDS_REVIEW
    attempts["n"] = 0

    def always_bad_rule(_prompt: str) -> str:
        attempts["n"] += 1
        return json.dumps(
            {
                "verdict": "FLAG",
                "violations": [
                    {"rule": "R99", "severity": "HIGH", "turn": 1, "evidence": "bad"}
                ],
                "summary": "Bad rule.",
            }
        )

    llm.set_mock_responder(always_bad_rule)
    fallback = audit_call(_base_call())
    assert attempts["n"] == 3
    assert fallback["verdict"] == "NEEDS_REVIEW"


def test_pass_with_violations_becomes_flag():
    def pass_with_violations(_prompt: str) -> str:
        return json.dumps(
            {
                "verdict": "PASS",
                "violations": [
                    {
                        "rule": "R2",
                        "severity": "CRITICAL",
                        "turn": 1,
                        "evidence": "do_not_call=true",
                    }
                ],
                "summary": "Contradictory output.",
            }
        )

    llm.set_mock_responder(pass_with_violations)
    result = audit_call(_base_call())

    assert result["verdict"] == "FLAG"
    assert len(result["violations"]) == 1
    assert result["violations"][0]["rule"] == "R2"
