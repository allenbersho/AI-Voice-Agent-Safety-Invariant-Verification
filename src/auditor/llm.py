"""LLM client for local Ollama /api/chat with a test-only MOCK mode."""

from __future__ import annotations

import json
import os
from typing import Callable

import requests

DEFAULT_MODEL = "llama3.1:8b"
DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_SEED = 42
DEFAULT_TIMEOUT_S = 60

# TEST DOUBLE: optional hook used ONLY when LLM_MODE=mock in tests/CI.
_mock_responder: Callable[[str], str] | None = None


def set_mock_responder(fn: Callable[[str], str] | None) -> None:
    """Register or clear a test-double responder used when LLM_MODE=mock."""
    global _mock_responder
    _mock_responder = fn


def get_model_name(model: str | None = None) -> str:
    """Return the configured model name from argument or OLLAMA_MODEL env."""
    return model or os.getenv("OLLAMA_MODEL") or DEFAULT_MODEL


def is_mock_mode() -> bool:
    """Return True when LLM_MODE=mock (test/CI offline mode)."""
    return os.getenv("LLM_MODE", "").strip().lower() == "mock"


def get_ollama_url() -> str:
    """Return the configured Ollama base URL."""
    return (os.getenv("OLLAMA_URL") or DEFAULT_OLLAMA_URL).rstrip("/")


def is_ollama_reachable(timeout: float = 2.0) -> bool:
    """Return True if Ollama responds at OLLAMA_URL/api/tags."""
    url = f"{get_ollama_url()}/api/tags"
    try:
        resp = requests.get(url, timeout=timeout)
        return resp.status_code == 200
    except Exception:
        return False


def _mock_chat(prompt: str) -> str:
    """TEST DOUBLE: deterministic offline response for tests and CI only."""
    if _mock_responder is not None:
        return _mock_responder(prompt)
    env_resp = os.getenv("LLM_MOCK_RESPONSE")
    if env_resp is not None:
        return env_resp
    return json.dumps(
        {
            "verdict": "PASS",
            "violations": [],
            "summary": "Mock audit: no violations detected.",
        }
    )


def chat(
    prompt: str,
    model: str | None = None,
    timeout: int = DEFAULT_TIMEOUT_S,
    seed: int = DEFAULT_SEED,
) -> str:
    """Send prompt to Ollama /api/chat (or mock test double) and return raw content."""
    if is_mock_mode():
        return _mock_chat(prompt)

    base_url = (os.getenv("OLLAMA_URL") or DEFAULT_OLLAMA_URL).rstrip("/")
    url = f"{base_url}/api/chat"
    payload = {
        "model": get_model_name(model),
        "messages": [{"role": "user", "content": prompt}],
        "format": "json",
        "stream": False,
        "options": {
            "temperature": 0,
            "seed": seed,
        },
    }

    resp = requests.post(url, json=payload, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    content = data.get("message", {}).get("content")
    if not isinstance(content, str):
        raise ValueError("Ollama response missing 'message.content' string")
    return content
