# Yubi Challenge: Problem 4 — AI Voice-Agent Compliance Auditor

A continuous auditor for AI voice-agent calls: new call transcripts (JSON) are validated, stored in SQLite with a unique `call_id` (exactly-once), judged by a local Llama model via Ollama against [POLICY.md](POLICY.md), and summarized in a static HTML dashboard and evaluation report.

## Prerequisites
- Python 3.11+
- Docker (optional)
- Ollama running locally with `ollama pull llama3.1:8b` (or set `OLLAMA_MODEL`)

Install dependencies:
```bash
make install
```

## Quick Start (`make run` & Docker)

### Local (`make run`)
```bash
make run
```
Initializes `data/auditor.db`, audits all calls in `data/samples/test`, and writes `reports/metrics.json` and `reports/index.html`.
- Uses `OLLAMA_URL` (defaults to `http://localhost:11434`).
- If Ollama is unreachable, `make run` prints a warning and automatically falls back to a clearly labeled **MOCK** mode (test double) so the end-to-end pipeline completes offline in seconds.

### Docker
```bash
docker build -t p4 .
docker run --rm -e OLLAMA_URL=http://host.docker.internal:11434 -v "${PWD}/reports:/app/reports" p4
```
- The container runs as a non-root user (`appuser`) on `python:3.11.9-slim` with pinned dependencies.
- `OLLAMA_URL` defaults to `http://host.docker.internal:11434` inside the container.
- If Ollama is unreachable from the container, it prints a warning and falls back to **MOCK** mode, writing `reports/metrics.json` and `reports/index.html` to the mounted `/app/reports` volume.

## Continuous Mode (`make watch`)
```bash
make watch
```
Polls `data/inbox/` every 2 seconds for `*.json` transcripts, moves invalid files to `data/rejected/` (recording `NEEDS_REVIEW`), moves valid files to `data/processed/`, and audits pending calls exactly once.

## Evaluation (`make eval`)
```bash
make eval
```
Evaluates `data/samples/test` in an isolated temporary database and writes `reports/metrics.json` with per-rule precision, recall, false positives, verdict accuracy, avg/p95 latency, and 100k-call throughput projection.

## How It Works
```
 inbox/ (new call JSON files)
    |
    v
 [1 WATCHER]  picks up new files every 2 s, validates JSON shape
    |
    v
 [2 DATABASE: SQLite]  table calls(call_id PRIMARY KEY, status: PENDING -> IN_PROGRESS -> DONE)
    |
    v
 [3 AUDITOR]  builds prompt = POLICY.md + transcript -> Ollama /api/chat (temperature 0, JSON)
    |          errors / invalid JSON after 2 retries -> verdict "NEEDS_REVIEW" (never PASS)
    v
 [4 DATABASE]  table audits(call_id PRIMARY KEY, verdict, violations_json, model, policy_version, latency_ms)
    |
    v
 [5 REPORT]  CLI summary + static reports/index.html + reports/metrics.json
```

## Policy
Rules `R1`–`R8` live in [POLICY.md](POLICY.md). Edit that file to change what is audited; every audit logs `policy_version` (first 8 chars of the SHA-256 hash of `POLICY.md`).

## Layout
- `src/auditor/`: `db.py`, `watcher.py`, `llm.py`, `audit.py`, `report.py`, `cli.py`
- `src/tools/`: `generate_samples.py`, `evaluate.py`
- `tests/`: unit and integration tests
- `data/`: `inbox/`, `samples/dev/`, `samples/test/`
- `docs/`: `CALL_FORMAT.md`
- `POLICY.md`, `Dockerfile`, `Makefile`, `requirements.txt`

## Tests
```bash
make test
```
Runs `pytest -q` offline using `LLM_MODE=mock`.
