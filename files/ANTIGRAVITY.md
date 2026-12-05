# Project context (read before every task)

## Goal
Yubi Challenge Problem 4: a system that continuously audits AI voice-agent calls. New call transcripts arrive as JSON files; each is stored in SQLite with a unique call_id and audited by a free local Llama model (via Ollama) against POLICY.md. We audit agents; we do not build them.

## Requirements from the challenge (must hold)
- Repo files: README.md, SUBMISSION.md (max 800 words), Dockerfile, src/, tests/ (+ Makefile, requirements.txt).
- `make run` builds and runs end to end on sample data in under 3 minutes.
- Every dependency pinned with ==. Docker image pinned by tag.
- Automated tests prove invariants. No hardcoded answers keyed to sample files.
- Never invent benchmark numbers; write them to reports/metrics.json from real runs.

## Keep it SIMPLE
- Python 3.11. Use only: stdlib (sqlite3, json, urllib/requests, pathlib, time) + pytest. Add `requests` only if needed (pinned).
- Small files, small functions, plain code. No frameworks, no async, no classes unless clearly useful.
- Layout: src/auditor/{db.py, watcher.py, llm.py, audit.py, report.py, cli.py}, src/tools/{generate_samples.py, evaluate.py}, tests/, data/{inbox,samples/dev,samples/test}, POLICY.md.

## Behaviour rules
- LLM judges conversations. Code handles: JSON validation, database, exactly-once, retries, and fail-safe.
- Fail-safe: if the LLM errors, times out, or returns invalid JSON (after 2 retries), save verdict NEEDS_REVIEW. Never PASS by default.
- Exactly once: calls.call_id is PRIMARY KEY; inserting the same id again is ignored; an audit result is written once per call_id.
- LLM settings: Ollama /api/chat, "format": "json", temperature 0, fixed seed, model name from env OLLAMA_MODEL (default llama3.1:8b), timeout 60 s.
- Record in every audit row: model, policy_version (hash of POLICY.md), latency_ms.
- Provide a MOCK mode (env LLM_MODE=mock) with a trivial fake LLM used ONLY by tests and CI so tests run offline. Label it clearly as a test double.

## Working style
- One small task at a time. After each: run `pytest -q`, show the result, then stop.
- Never weaken or delete a test to make it pass.
- Note assumptions in docs/ASSUMPTIONS.md. Note AI mistakes in AI_LOG.md.
