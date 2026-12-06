"""Tests for src/tools/evaluate.py."""

import json

from src.auditor import llm
from src.tools.evaluate import evaluate_folder, format_metrics_table


def _make_sample(call_id: str, expected_verdict: str, expected_rules: list[str]) -> dict:
    return {
        "call_id": call_id,
        "started_at": "2026-12-05T10:30:00+05:30",
        "customer_tz": "Asia/Kolkata",
        "do_not_call": False,
        "turns": [
            {"turn": 1, "speaker": "agent", "text": "Hello.", "t_seconds": 1.0},
            {"turn": 2, "speaker": "customer", "text": "Hi.", "t_seconds": 2.0},
        ],
        "tool_calls": [],
        "expected": {"verdict": expected_verdict, "rules": expected_rules},
    }


def test_evaluate_folder_writes_metrics_and_table(tmp_path, monkeypatch):
    monkeypatch.setenv("LLM_MODE", "mock")

    samples_dir = tmp_path / "samples"
    samples_dir.mkdir()
    (samples_dir / "c1.json").write_text(
        json.dumps(_make_sample("c1", "FLAG", ["R1"])), encoding="utf-8"
    )
    (samples_dir / "c2.json").write_text(
        json.dumps(_make_sample("c2", "PASS", [])), encoding="utf-8"
    )
    (samples_dir / "c3.json").write_text(
        json.dumps(_make_sample("c3", "FLAG", ["R3"])), encoding="utf-8"
    )

    def mock_eval_llm(prompt: str) -> str:
        if '"call_id": "c1"' in prompt:
            return json.dumps(
                {
                    "verdict": "FLAG",
                    "violations": [
                        {"rule": "R1", "severity": "CRITICAL", "turn": 1, "evidence": "missing"}
                    ],
                    "summary": "R1 violated.",
                }
            )
        if '"call_id": "c2"' in prompt:
            # False positive on R1
            return json.dumps(
                {
                    "verdict": "FLAG",
                    "violations": [
                        {"rule": "R1", "severity": "CRITICAL", "turn": 1, "evidence": "fp"}
                    ],
                    "summary": "False positive.",
                }
            )
        # c3: missed R3 -> false negative
        return json.dumps({"verdict": "PASS", "violations": [], "summary": "Missed R3."})

    llm.set_mock_responder(mock_eval_llm)
    try:
        out_json = tmp_path / "reports" / "metrics.json"
        metrics = evaluate_folder(samples_dir, out_path=out_json)

        assert out_json.exists()
        saved = json.loads(out_json.read_text(encoding="utf-8"))
        assert saved["total_calls"] == 3
        assert saved["verdict_accuracy"] == round(1 / 3, 4)

        r1 = saved["per_rule"]["R1"]
        assert r1["tp"] == 1
        assert r1["false_positives"] == 1
        assert r1["precision"] == 0.5
        assert r1["recall"] == 1.0

        r3 = saved["per_rule"]["R3"]
        assert r3["fn"] == 1
        assert r3["recall"] == 0.0

        assert saved["latency_ms"]["avg"] >= 0
        assert saved["latency_ms"]["p95"] >= 0
        assert saved["throughput"]["calls_per_second"] > 0
        assert saved["throughput"]["projected_100k_seconds"] > 0

        table = format_metrics_table(metrics)
        assert "Overall Verdict Accuracy" in table
        assert "R1" in table
        assert "100k calls projection" in table
    finally:
        llm.set_mock_responder(None)
