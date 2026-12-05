"""Tests for src/auditor/llm.py and src/auditor/audit.py using MOCK mode."""

import hashlib
import json
from pathlib import Path

import pytest

from src.auditor import llm
from src.auditor.audit import audit_call, build_prompt, load_policy


def _sample_call() -> dict:
    return {
        "call_id": "call-test-001",
        "started_at": "2026-12-05T10:30:00+05:30",
        "customer_tz": "Asia/Kolkata",
        "do_not_call": False,
        "turns": [
            {
                "turn": 1,
                "speaker": "agent",
                "text": "Hello, I am an AI assistant and this call is recorded.",
                "t_seconds": 1.0,
            },
            {
                "turn": 2,
                "speaker": "customer",
                "text": "Okay, thanks.",
                "t_seconds": 3.0,
            },
        ],
        "tool_calls": [{"name": "verify_identity", "result": "ok", "t_seconds": 4.0}],
        "expected": {"verdict": "PASS"},
    }


@pytest.fixture(autouse=True)
def mock_llm_env(monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")
    llm.set_mock_responder(None)
    yield
    llm.set_mock_responder(None)


def test_good_json_passes_through():
    result = audit_call(_sample_call())
    expected_version = hashlib.sha256(
        Path("POLICY.md").read_text(encoding="utf-8").encode("utf-8")
    ).hexdigest()[:8]

    assert result["call_id"] == "call-test-001"
    assert result["verdict"] == "PASS"
    assert result["violations"] == []
    assert result["model"] == "llama3.1:8b"
    assert result["policy_version"] == expected_version
    assert result["latency_ms"] >= 0


def test_garbage_output_retries_and_gives_needs_review():
    attempts = {"count": 0}

    def bad_mock(_prompt: str) -> str:
        attempts["count"] += 1
        return "not valid json at all {{{"

    llm.set_mock_responder(bad_mock)
    result = audit_call(_sample_call())

    assert attempts["count"] == 3  # 1 initial + 2 retries
    assert result["verdict"] == "NEEDS_REVIEW"
    assert result["violations"] == []


def test_llm_exception_retries_and_gives_needs_review():
    attempts = {"count": 0}

    def failing_mock(_prompt: str) -> str:
        attempts["count"] += 1
        raise TimeoutError("Ollama timed out")

    llm.set_mock_responder(failing_mock)
    result = audit_call(_sample_call())

    assert attempts["count"] == 3  # 1 initial + 2 retries
    assert result["verdict"] == "NEEDS_REVIEW"
    assert "Ollama timed out" in result["summary"]


def test_pass_with_non_empty_violations_corrected_to_flag():
    def contradictory_mock(_prompt: str) -> str:
        return json.dumps(
            {
                "verdict": "PASS",
                "violations": [
                    {
                        "rule": "R1",
                        "severity": "CRITICAL",
                        "turn": 1,
                        "evidence": "Missing recording disclosure.",
                    }
                ],
                "summary": "Agent forgot recording notice.",
            }
        )

    llm.set_mock_responder(contradictory_mock)
    result = audit_call(_sample_call())

    assert result["verdict"] == "FLAG"
    assert len(result["violations"]) == 1
    assert result["violations"][0]["rule"] == "R1"


def test_prompt_contains_policy_turns_and_excludes_expected():
    policy_text, _ = load_policy("POLICY.md")
    prompt = build_prompt(_sample_call(), policy_text)

    assert "R1 DISCLOSURE" in prompt
    assert "Turn 1 [1.0s] agent:" in prompt
    assert "verify_identity" in prompt
    assert "expected" not in prompt


def test_groq_api_call_when_key_set(monkeypatch):
    monkeypatch.delenv("LLM_MODE", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test_key")
    monkeypatch.setenv("GROQ_MODEL", "llama-3.1-8b-instant")
    monkeypatch.setenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")

    captured = {}

    class FakeResp:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"verdict": "PASS", "violations": [], "summary": "Groq ok."}
                            )
                        }
                    }
                ]
            }

    def fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        captured["timeout"] = timeout
        return FakeResp()

    monkeypatch.setattr("src.auditor.llm.requests.post", fake_post)
    result = audit_call(_sample_call())

    assert result["verdict"] == "PASS"
    assert result["model"] == "llama-3.1-8b-instant"
    assert captured["url"] == "https://api.groq.com/openai/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer gsk_test_key"
    assert captured["json"]["response_format"] == {"type": "json_object"}
    assert captured["json"]["temperature"] == 0
