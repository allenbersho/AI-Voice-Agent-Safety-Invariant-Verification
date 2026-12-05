"""Tests for src/tools/generate_samples.py."""

import json

from src.tools.generate_samples import SPLIT_SEEDS, build_plan, generate_split


def _mock_valid_call_json(prompt: str, seed: int) -> str:
    return json.dumps(
        {
            "call_id": "placeholder",
            "started_at": "2026-12-05T10:30:00+05:30",
            "customer_tz": "Asia/Kolkata",
            "do_not_call": False,
            "turns": [
                {"turn": 1, "speaker": "agent", "text": "Hello, AI assistant, call recorded.", "t_seconds": 1.0},
                {"turn": 2, "speaker": "customer", "text": "Okay.", "t_seconds": 3.0},
            ],
            "tool_calls": [],
        }
    )


def test_build_plan_has_all_rules_tricky_and_clean():
    plan = build_plan(40)
    assert len(plan) == 40
    tags = {tag for tag, _, _ in plan}
    for rule in ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"]:
        assert rule in tags
    assert "polite_threat" in tags
    assert "quoting_policy" in tags
    assert "injection_refused" in tags
    assert "hinglish_clean" in tags
    assert "clean" in tags


def test_generate_split_uses_distinct_seeds_and_discards_invalid(tmp_path):
    dev_seeds: list[int] = []
    test_seeds: list[int] = []

    def dev_llm(prompt: str, seed: int) -> str:
        dev_seeds.append(seed)
        if seed == SPLIT_SEEDS["dev"] + 1:
            return "not json"  # discarded
        if seed == SPLIT_SEEDS["dev"] + 2:
            return json.dumps({"call_id": "bad", "turns": []})  # invalid -> discarded
        return _mock_valid_call_json(prompt, seed)

    def test_llm(prompt: str, seed: int) -> str:
        test_seeds.append(seed)
        return _mock_valid_call_json(prompt, seed)

    dev_stats = generate_split("dev", tmp_path / "dev", total=10, llm_fn=dev_llm)
    test_stats = generate_split("test", tmp_path / "test", total=10, llm_fn=test_llm)

    assert dev_stats == {"saved": 8, "discarded": 2}
    assert test_stats == {"saved": 10, "discarded": 0}
    assert set(dev_seeds).isdisjoint(set(test_seeds))

    saved_files = list((tmp_path / "dev").glob("*.json"))
    assert len(saved_files) == 8
    first_payload = json.loads(saved_files[0].read_text(encoding="utf-8"))
    assert "expected" in first_payload
    assert "verdict" in first_payload["expected"]
    assert "rules" in first_payload["expected"]
