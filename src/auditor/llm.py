"""LLM client for Groq API (when GROQ_API_KEY is set), local Ollama /api/chat, and test MOCK mode."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Callable

import requests

DEFAULT_MODEL = "llama3.1:8b"
DEFAULT_GROQ_MODEL = "llama-3.1-8b-instant"
DEFAULT_GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_SEED = 42
DEFAULT_TIMEOUT_S = 60

# TEST DOUBLE: optional hook used ONLY when LLM_MODE=mock in tests/CI.
_mock_responder: Callable[[str], str] | None = None


def load_dotenv(env_path: str | Path = ".env") -> None:
    """Load key=value pairs from .env into os.environ without overwriting existing vars."""
    path = Path(env_path)
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            os.environ.setdefault(key, val)


def set_mock_responder(fn: Callable[[str], str] | None) -> None:
    """Register or clear a test-double responder used when LLM_MODE=mock."""
    global _mock_responder
    _mock_responder = fn


def get_groq_api_key() -> str:
    """Return GROQ_API_KEY (or GROK_API_KEY alias) after loading .env, or '' if unset."""
    load_dotenv()
    return (os.getenv("GROQ_API_KEY") or os.getenv("GROK_API_KEY") or "").strip()


def get_groq_base_url() -> str:
    """Return the Groq base URL, routing gsk_ keys away from xAI's default URL."""
    base_url = (
        os.getenv("GROQ_BASE_URL")
        or os.getenv("GROK_BASE_URL")
        or DEFAULT_GROQ_BASE_URL
    ).rstrip("/")
    api_key = get_groq_api_key()
    if (os.getenv("GROQ_API_KEY") or api_key.startswith("gsk_")) and "api.x.ai" in base_url:
        return DEFAULT_GROQ_BASE_URL
    return base_url


def get_model_name(model: str | None = None) -> str:
    """Return the configured model name for Groq or Ollama."""
    if model:
        return model
    if not is_mock_mode() and get_groq_api_key():
        chosen = os.getenv("GROQ_MODEL") or os.getenv("GROK_MODEL") or DEFAULT_GROQ_MODEL
        if "groq.com" in get_groq_base_url() and chosen.startswith("grok-"):
            return DEFAULT_GROQ_MODEL
        return chosen
    return os.getenv("OLLAMA_MODEL") or DEFAULT_MODEL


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


def _groq_chat(
    prompt: str,
    api_key: str,
    model: str | None = None,
    timeout: int = DEFAULT_TIMEOUT_S,
    seed: int = DEFAULT_SEED,
) -> str:
    base_url = get_groq_base_url()
    url = f"{base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": get_model_name(model),
        "messages": [{"role": "user", "content": prompt}],
        "response_format": {"type": "json_object"},
        "temperature": 0,
        "seed": seed,
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    choices = data.get("choices") or []
    content = choices[0].get("message", {}).get("content") if choices else None
    if not isinstance(content, str):
        raise ValueError("Groq response missing 'choices[0].message.content' string")
    return content


def chat(
    prompt: str,
    model: str | None = None,
    timeout: int = DEFAULT_TIMEOUT_S,
    seed: int = DEFAULT_SEED,
) -> str:
    """Send prompt to Groq API (if GROQ_API_KEY set), Ollama /api/chat, or mock test double."""
    if is_mock_mode():
        return _mock_chat(prompt)

    api_key = get_groq_api_key()
    if api_key:
        return _groq_chat(prompt, api_key=api_key, model=model, timeout=timeout, seed=seed)

    base_url = get_ollama_url()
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
