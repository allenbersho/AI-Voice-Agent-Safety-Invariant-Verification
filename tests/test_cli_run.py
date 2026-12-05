"""Tests for `cli.py run` end-to-end and Ollama-unreachable MOCK fallback."""

import json

from src.auditor import cli, llm


def test_cli_run_falls_back_to_mock_when_ollama_unreachable(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("LLM_MODE", raising=False)
    monkeypatch.setattr(llm, "get_grok_api_key", lambda: "")
    monkeypatch.setattr(llm, "is_ollama_reachable", lambda timeout=2.0: False)
    llm.set_mock_responder(None)

    samples_dir = tmp_path / "samples"
    samples_dir.mkdir()
    (samples_dir / "s1.json").write_text(
        json.dumps(
            {
                "call_id": "run-001",
                "started_at": "2026-12-05T10:30:00+05:30",
                "customer_tz": "Asia/Kolkata",
                "do_not_call": False,
                "turns": [
                    {"turn": 1, "speaker": "agent", "text": "Hi, AI assistant, recorded.", "t_seconds": 1.0},
                    {"turn": 2, "speaker": "customer", "text": "Thanks.", "t_seconds": 2.0},
                ],
                "expected": {"verdict": "PASS", "rules": []},
            }
        ),
        encoding="utf-8",
    )

    db_path = tmp_path / "auditor.db"
    metrics_out = tmp_path / "reports" / "metrics.json"
    html_out = tmp_path / "reports" / "index.html"

    rc = cli.main(
        [
            "run",
            "--samples-dir",
            str(samples_dir),
            "--db",
            str(db_path),
            "--metrics-out",
            str(metrics_out),
            "--html-out",
            str(html_out),
        ]
    )
    assert rc == 0
    captured = capsys.readouterr()
    assert "WARNING: Ollama is unreachable" in captured.err
    assert "MOCK mode" in captured.err
    assert db_path.exists()
    assert metrics_out.exists()
    assert html_out.exists()
