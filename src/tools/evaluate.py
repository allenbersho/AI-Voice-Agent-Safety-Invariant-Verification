"""Evaluate the auditor against labeled sample calls and write reports/metrics.json."""

from __future__ import annotations

import argparse
import json
import math
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.auditor.audit import audit_call
from src.auditor.db import init_db, insert_call, save_audit

RULES = ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"]


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, math.ceil(pct * len(sorted_vals)) - 1))
    return sorted_vals[idx]


def evaluate_folder(
    samples_dir: str | Path = "data/samples/test",
    out_path: str | Path = "reports/metrics.json",
    policy_path: str | Path = "POLICY.md",
    model: str | None = None,
) -> dict[str, Any]:
    """Audit all *.json calls in samples_dir using a temp DB and write metrics."""
    samples_path = Path(samples_dir)
    files = sorted(samples_path.glob("*.json"))

    per_rule_counts: dict[str, dict[str, int]] = {
        r: {"tp": 0, "fp": 0, "fn": 0} for r in RULES
    }
    latencies: list[float] = []
    verdict_matches = 0
    verdict_total = 0
    used_model = ""
    policy_version = ""

    wall_start = time.perf_counter()
    with tempfile.TemporaryDirectory() as tmpdir:
        conn = init_db(Path(tmpdir) / "eval.db")
        try:
            for path in files:
                call = json.loads(path.read_text(encoding="utf-8"))
                call_id = call["call_id"]
                metadata = {
                    "started_at": call.get("started_at"),
                    "customer_tz": call.get("customer_tz"),
                    "do_not_call": call.get("do_not_call"),
                    "tool_calls": call.get("tool_calls") or [],
                }
                insert_call(conn, call_id, call["turns"], metadata_json=metadata)

                result = audit_call(call, policy_path=policy_path, model=model)
                save_audit(
                    conn,
                    call_id=result["call_id"],
                    verdict=result["verdict"],
                    violations_json=result["violations"],
                    summary=result["summary"],
                    model=result["model"],
                    policy_version=result["policy_version"],
                    latency_ms=result["latency_ms"],
                )

                used_model = result["model"]
                policy_version = result["policy_version"]
                latencies.append(float(result["latency_ms"]))

                expected = call.get("expected") or {}
                exp_verdict = expected.get("verdict")
                if exp_verdict is not None:
                    verdict_total += 1
                    if result["verdict"] == exp_verdict:
                        verdict_matches += 1

                exp_rules = set(expected.get("rules") or [])
                pred_rules = {
                    v.get("rule") for v in result["violations"] if v.get("rule")
                }

                for r in exp_rules | pred_rules:
                    if r not in per_rule_counts:
                        per_rule_counts[r] = {"tp": 0, "fp": 0, "fn": 0}

                for r in per_rule_counts:
                    in_exp = r in exp_rules
                    in_pred = r in pred_rules
                    if in_exp and in_pred:
                        per_rule_counts[r]["tp"] += 1
                    elif not in_exp and in_pred:
                        per_rule_counts[r]["fp"] += 1
                    elif in_exp and not in_pred:
                        per_rule_counts[r]["fn"] += 1
        finally:
            conn.close()

    wall_seconds = max(time.perf_counter() - wall_start, 1e-9)
    total_calls = len(files)
    calls_per_sec = total_calls / wall_seconds if total_calls > 0 else 0.0
    proj_100k_s = (100_000.0 / calls_per_sec) if calls_per_sec > 0 else None

    per_rule: dict[str, dict[str, Any]] = {}
    for r, c in per_rule_counts.items():
        tp, fp, fn = c["tp"], c["fp"], c["fn"]
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        per_rule[r] = {
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "false_positives": fp,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
        }

    sorted_lat = sorted(latencies)
    avg_lat = sum(sorted_lat) / len(sorted_lat) if sorted_lat else 0.0
    p95_lat = _percentile(sorted_lat, 0.95)

    metrics: dict[str, Any] = {
        "samples_dir": str(samples_path),
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "model": used_model,
        "policy_version": policy_version,
        "total_calls": total_calls,
        "verdict_accuracy": round(
            verdict_matches / verdict_total if verdict_total > 0 else 0.0, 4
        ),
        "per_rule": per_rule,
        "latency_ms": {
            "avg": round(avg_lat, 2),
            "p95": round(p95_lat, 2),
        },
        "throughput": {
            "wall_seconds": round(wall_seconds, 4),
            "calls_per_second": round(calls_per_sec, 4),
            "projected_100k_seconds": round(proj_100k_s, 1) if proj_100k_s is not None else None,
            "projected_100k_hours": round(proj_100k_s / 3600.0, 2) if proj_100k_s is not None else None,
        },
    }

    out_file = Path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    return metrics


def format_metrics_table(metrics: dict[str, Any]) -> str:
    """Format evaluation metrics as a readable plain-text table."""
    lines = [
        f"Evaluation: {metrics['samples_dir']} (calls={metrics['total_calls']}, model={metrics['model']})",
        f"Overall Verdict Accuracy: {metrics['verdict_accuracy']:.2%}",
        "",
        f"{'Rule':<6} {'TP':>4} {'FP':>4} {'FN':>4} {'Prec':>8} {'Recall':>8}",
        "-" * 38,
    ]
    for rule, stats in metrics["per_rule"].items():
        lines.append(
            f"{rule:<6} {stats['tp']:>4} {stats['false_positives']:>4} {stats['fn']:>4} "
            f"{stats['precision']:>8.2%} {stats['recall']:>8.2%}"
        )

    lat = metrics["latency_ms"]
    tp = metrics["throughput"]
    lines.extend(
        [
            "",
            f"Latency: avg={lat['avg']:.2f} ms, p95={lat['p95']:.2f} ms",
            (
                f"Throughput: {tp['calls_per_second']:.2f} calls/s | "
                f"100k calls projection: {tp['projected_100k_hours']} hours"
            ),
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate auditor on labeled sample calls")
    parser.add_argument("--samples-dir", default="data/samples/test")
    parser.add_argument("--out", default="reports/metrics.json")
    parser.add_argument("--policy", default="POLICY.md")
    parser.add_argument("--model", default=None)
    args = parser.parse_args(argv)

    metrics = evaluate_folder(
        samples_dir=args.samples_dir,
        out_path=args.out,
        policy_path=args.policy,
        model=args.model,
    )
    print(format_metrics_table(metrics))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
