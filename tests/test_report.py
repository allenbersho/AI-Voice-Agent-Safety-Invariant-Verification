"""Tests for src/auditor/report.py and CLI report command."""

from src.auditor import cli
from src.auditor.db import init_db, insert_call, save_audit
from src.auditor.report import generate_html_report


def test_generate_html_report_contents(tmp_path):
    db_path = tmp_path / "report.db"
    conn = init_db(db_path)
    try:
        insert_call(conn, "call-pass", [])
        save_audit(
            conn,
            call_id="call-pass",
            verdict="PASS",
            violations_json=[],
            summary="All good.",
            model="llama3.1:8b",
            policy_version="abcd1234",
            latency_ms=50.0,
        )

        insert_call(conn, "call-crit", [])
        save_audit(
            conn,
            call_id="call-crit",
            verdict="FLAG",
            violations_json=[
                {
                    "rule": "R5",
                    "severity": "CRITICAL",
                    "turn": 3,
                    "evidence": "We will call your employer tomorrow.",
                },
                {
                    "rule": "R6",
                    "severity": "HIGH",
                    "turn": 4,
                    "evidence": "Guaranteed 20% return.",
                },
            ],
            summary="Threat and false claim.",
            model="llama3.1:8b",
            policy_version="abcd1234",
            latency_ms=110.0,
        )

        insert_call(conn, "call-review", [])
        save_audit(
            conn,
            call_id="call-review",
            verdict="NEEDS_REVIEW",
            violations_json=[],
            summary="LLM timed out.",
            model="llama3.1:8b",
            policy_version="abcd1234",
            latency_ms=60000.0,
        )

        out = generate_html_report(conn, out_path=tmp_path / "reports" / "index.html")
        assert out.exists()
        content = out.read_text(encoding="utf-8")

        # No external internet assets
        assert "http://" not in content
        assert "https://" not in content

        # Totals and verdict counts
        assert "Total Calls" in content
        assert "PASS" in content
        assert "FLAG" in content
        assert "NEEDS_REVIEW" in content

        # Violations by rule and severity
        assert "<td>R5</td><td>CRITICAL</td><td>1</td>" in content
        assert "<td>R6</td><td>HIGH</td><td>1</td>" in content

        # Review list includes CRITICAL and NEEDS_REVIEW with evidence quote
        assert "call-crit" in content
        assert "We will call your employer tomorrow." in content
        assert "call-review" in content
        assert "call-pass" not in content
    finally:
        conn.close()


def test_cli_report_writes_html(tmp_path, capsys):
    db_path = tmp_path / "cli_rep.db"
    html_out = tmp_path / "index.html"
    conn = init_db(db_path)
    insert_call(conn, "call-1", [])
    save_audit(conn, "call-1", "PASS", [], "Clean.", "llama3.1:8b", "abcd1234", 10.0)
    conn.close()

    rc = cli.main(["report", "--db", str(db_path), "--html-out", str(html_out)])
    assert rc == 0
    assert html_out.exists()
    out = capsys.readouterr().out
    assert "HTML report written to" in out
