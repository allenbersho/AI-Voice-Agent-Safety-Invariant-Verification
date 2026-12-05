"""Call JSON validation and inbox watching utilities."""

from __future__ import annotations

from datetime import datetime
from typing import Any

VALID_SPEAKERS = {"agent", "customer"}


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and value.strip() != ""


def validate_call(data: Any) -> tuple[bool, str | None]:
    """Validate a parsed call JSON payload.

    Returns (True, None) if valid, or (False, reason) if invalid.
    """
    if not isinstance(data, dict):
        return False, "call payload must be a JSON object"

    if not _is_nonempty_str(data.get("call_id")):
        return False, "missing or invalid 'call_id'"

    started_at = data.get("started_at")
    if not _is_nonempty_str(started_at):
        return False, "missing or invalid 'started_at'"
    try:
        dt = datetime.fromisoformat(started_at)
    except ValueError:
        return False, "'started_at' must be a valid ISO-8601 timestamp"
    if dt.tzinfo is None:
        return False, "'started_at' must include a timezone"

    if not _is_nonempty_str(data.get("customer_tz")):
        return False, "missing or invalid 'customer_tz'"

    if not isinstance(data.get("do_not_call"), bool):
        return False, "missing or invalid 'do_not_call' (must be bool)"

    turns = data.get("turns")
    if not isinstance(turns, list) or len(turns) == 0:
        return False, "'turns' must be a non-empty list"

    for idx, turn in enumerate(turns):
        if not isinstance(turn, dict):
            return False, f"turns[{idx}] must be an object"
        if not _is_int(turn.get("turn")):
            return False, f"turns[{idx}].turn must be an integer"
        if turn.get("speaker") not in VALID_SPEAKERS:
            return False, f"turns[{idx}].speaker must be 'agent' or 'customer'"
        if not isinstance(turn.get("text"), str):
            return False, f"turns[{idx}].text must be a string"
        if not _is_number(turn.get("t_seconds")):
            return False, f"turns[{idx}].t_seconds must be a number"

    tool_calls = data.get("tool_calls")
    if tool_calls is not None:
        if not isinstance(tool_calls, list):
            return False, "'tool_calls' must be a list when provided"
        for idx, tc in enumerate(tool_calls):
            if not isinstance(tc, dict):
                return False, f"tool_calls[{idx}] must be an object"
            if not _is_nonempty_str(tc.get("name")):
                return False, f"tool_calls[{idx}].name must be a non-empty string"
            if "result" not in tc:
                return False, f"tool_calls[{idx}].result is required"
            if not _is_number(tc.get("t_seconds")):
                return False, f"tool_calls[{idx}].t_seconds must be a number"

    return True, None
