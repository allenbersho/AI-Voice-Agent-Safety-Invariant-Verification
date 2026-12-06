# AI Assistance Audit Log
Tools: Antigravity coding agent, Groq (`openai/gpt-oss-20b`) / Ollama (`llama3.1:8b`) as runtime judge.

## Entry 1: Missing `FLAG` verdict key in `db.counts()`
- Commit: `36a185a`
- What I asked: Implement `watcher.py`, `report.py`, and `cli.py` with `FLAG` / `PASS` / `NEEDS_REVIEW` verdicts matching `POLICY.md`.
- What the AI produced (the flaw): `db.counts()` initialized `"PASS"`, `"FAIL"`, and `"NEEDS_REVIEW"`, omitting `"FLAG"`, while `report.format_report()` read `c['FLAG']`.
- How I found it: `pytest -q` failed in `test_cli_audit_file_and_report` with `KeyError: 'FLAG'` at `src/auditor/report.py:18`.
- Diagnosis and fix, plus the test guarding it: Added `"FLAG": 0` to `counts()` initialization in `src/auditor/db.py`; guarded by `test_cli_audit_file_and_report` in `tests/test_watcher.py` and `test_generate_html_report_contents` in `tests/test_report.py`.

## Entry 2: Groq API `404 model_not_found` and `.env` leakage into mock tests
- Commit: `b0ea74b`, `b2d471c`
- What I asked: Route LLM calls to the user's Groq API key from `.env` while keeping offline `LLM_MODE=mock` tests isolated.
- What the AI produced (the flaw): `llm.get_model_name()` defaulted to `llama-3.1-8b-instant` (not enabled on the user's Groq account, returning `404 model_not_found`) and read `.env` even when `LLM_MODE=mock` was active.
- How I found it: Live `cli.py audit-file` returned `NEEDS_REVIEW` (`404`), and `pytest -q` failed in `test_good_json_passes_through` and `test_cli_run_falls_back_to_mock_when_ollama_unreachable`.
- Diagnosis and fix, plus the test guarding it: Queried Groq `/models`, switched `DEFAULT_GROQ_MODEL` to `"openai/gpt-oss-20b"`, and skipped `.env` key lookup in `get_model_name()` when `is_mock_mode()` is True; guarded by `test_good_json_passes_through`, `test_groq_api_call_when_key_set`, and `test_cli_run_falls_back_to_mock_when_ollama_unreachable`.
