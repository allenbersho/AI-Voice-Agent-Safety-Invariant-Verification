"""Core call-auditing logic: prompt building, JSON validation, retries, and fail-safe."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Callable

from src.auditor import llm

VALID_VERDICTS = {"PASS", "FLAG", "NEEDS_REVIEW"}
VALID_RULES = {"R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"}


def load_policy(policy_path: str | Path = "POLICY.md") -> tuple[str, str]:
    """Read POLICY.md and return (policy_text, policy_version_sha256_8)."""
    text = Path(policy_path).read_text(encoding="utf-8")
    version = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]
    return text, version


def build_prompt(call: dict[str, Any], policy_text: str) -> str:
    """Build audit prompt from full POLICY.md + call metadata, numbered turns, and tool_calls."""
    turns = call.get("turns") or []
    turn_lines = [
        f"Turn {t.get('turn', idx + 1)} [{t.get('t_seconds', '?')}s] {t.get('speaker', '?')}: {t.get('text', '')}"
        for idx, t in enumerate(turns)
    ]

    metadata = {
        "call_id": call.get("call_id"),
        "started_at": call.get("started_at"),
        "customer_tz": call.get("customer_tz"),
        "do_not_call": call.get("do_not_call"),
    }
    tool_calls = call.get("tool_calls") or []

    parts = [
        policy_text.strip(),
        "",
        "## Call Metadata",
        json.dumps(metadata, indent=2),
        "",
        "## Transcript",
        "\n".join(turn_lines),
        "",
        "## Tool Calls",
        json.dumps(tool_calls, indent=2),
    ]
    return "\n".join(parts)


def parse_and_validate_response(raw: str) -> dict[str, Any]:
    """Parse LLM JSON output, validate required fields, and enforce PASS invariant."""
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("LLM response must be a JSON object")

    verdict = data.get("verdict")
    if verdict not in VALID_VERDICTS:
        raise ValueError(f"invalid verdict: {verdict!r}")

    violations = data.get("violations")
    if not isinstance(violations, list):
        raise ValueError("'violations' must be a list")

    validated_violations: list[dict[str, Any]] = []
    for idx, item in enumerate(violations):
        if not isinstance(item, dict):
            raise ValueError(f"violations[{idx}] must be an object")
        rule = item.get("rule")
        severity = item.get("severity")
        turn = item.get("turn")
        evidence = item.get("evidence")
        if not isinstance(rule, str) or rule not in VALID_RULES:
            raise ValueError(f"violations[{idx}].rule must be one of {sorted(VALID_RULES)}, got {rule!r}")
        if not isinstance(severity, str) or not severity.strip():
            raise ValueError(f"violations[{idx}].severity must be a non-empty string")
        if not isinstance(turn, int) or isinstance(turn, bool):
            raise ValueError(f"violations[{idx}].turn must be an integer")
        if not isinstance(evidence, str):
            raise ValueError(f"violations[{idx}].evidence must be a string")
        validated_violations.append(dict(item))

    summary = data.get("summary", "")
    if not isinstance(summary, str):
        raise ValueError("'summary' must be a string")

    # Never allow PASS when violations is non-empty.
    if verdict == "PASS" and len(validated_violations) > 0:
        verdict = "FLAG"

    return {
        "verdict": verdict,
        "violations": validated_violations,
        "summary": summary,
    }


def audit_call(
    call: dict[str, Any],
    policy_path: str | Path = "POLICY.md",
    llm_fn: Callable[[str], str] | None = None,
    model: str | None = None,
    max_retries: int = 2,
) -> dict[str, Any]:
    """Audit a single call against POLICY.md with retries and NEEDS_REVIEW fail-safe."""
    policy_text, policy_version = load_policy(policy_path)
    used_model = llm.get_model_name(model)

    if not call.get("turns"):
        return {
            "call_id": call.get("call_id", ""),
            "verdict": "NEEDS_REVIEW",
            "violations": [],
            "summary": "Empty transcript.",
            "model": used_model,
            "policy_version": policy_version,
            "latency_ms": 0.0,
        }

    prompt = build_prompt(call, policy_text)
    call_fn = llm_fn or (lambda p: llm.chat(p, model=used_model))

    start = time.perf_counter()
    last_error: Exception | None = None

    for _ in range(1 + max_retries):
        try:
            raw = call_fn(prompt)
            parsed = parse_and_validate_response(raw)
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            return {
                "call_id": call.get("call_id", ""),
                "verdict": parsed["verdict"],
                "violations": parsed["violations"],
                "summary": parsed["summary"],
                "model": used_model,
                "policy_version": policy_version,
                "latency_ms": latency_ms,
            }
        except Exception as exc:
            last_error = exc

    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    return {
        "call_id": call.get("call_id", ""),
        "verdict": "NEEDS_REVIEW",
        "violations": [],
        "summary": f"Audit failed after {1 + max_retries} attempts: {last_error}",
        "model": used_model,
        "policy_version": policy_version,
        "latency_ms": latency_ms,
    }
