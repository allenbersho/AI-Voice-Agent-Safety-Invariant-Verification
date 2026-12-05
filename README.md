# Yubi Challenge: Problem 4, AI Voice Agent Safety & Invariant Verification

A continuous auditor: new call transcripts (JSON) are stored in SQLite with a unique `call_id` and judged by a local Llama model against an explicit written policy ([POLICY.md](POLICY.md)).

## Prerequisites
Python 3.11, Docker (optional), Ollama with `ollama pull llama3.1:8b` (or set `OLLAMA_MODEL`).

Install Python dependencies:
```bash
make install
```

## One command
```bash
make run
```
Audits the sample test calls in `data/samples/test/`, writes `reports/metrics.json` and `reports/index.html`.
- Local default: uses `OLLAMA_URL=http://localhost:11434`.
- If Ollama is not running, it prints a warning and falls back to a clearly labeled **MOCK** mode (test double).

Docker:
```bash
docker build -t p4 .
docker run --rm -e OLLAMA_URL=http://host.docker.internal:11434 -v "${PWD}/reports:/app/reports" p4
```
- Container default: `OLLAMA_URL=http://host.docker.internal:11434`, running as non-root `appuser` on `python:3.11.9-slim`.
- If Ollama is unreachable from the container, it prints a warning and falls back to **MOCK** mode.

## Continuous mode
```bash
make watch        # then drop call JSON files into data/inbox/
```
Scans `data/inbox/` every 2 seconds, validates against [docs/CALL_FORMAT.md](docs/CALL_FORMAT.md), moves invalid files to `data/rejected/` (recording `NEEDS_REVIEW`), moves valid files to `data/processed/`, and audits each pending call once.

## Evaluation
```bash
make eval         # evaluates data/samples/test/ -> reports/metrics.json
```

## How it works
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
 [3 AUDITOR]  builds prompt = POLICY.md + transcript -> Llama (temperature 0, JSON output)
    |          errors / invalid JSON after 2 retries -> verdict "NEEDS_REVIEW" (never PASS)
    v
 [4 DATABASE]  table audits(call_id PRIMARY KEY, verdict, violations_json, model, policy_version, latency_ms)
    |
    v
 [5 REPORT]  CLI + static HTML dashboard (reports/index.html) + metrics (reports/metrics.json)
```
Call transcripts arrive as JSON files in `data/inbox/` and are validated before entering SQLite. Each unique `call_id` is audited once by a local Llama model against `POLICY.md`, with code enforcing retries and a `NEEDS_REVIEW` fail-safe. Results are summarized in the CLI and a self-contained HTML dashboard.

## Policy
Rules `R1`–`R8` are in [POLICY.md](POLICY.md). Edit it to change what is audited.

## Layout
- `src/auditor`: `db.py`, `watcher.py`, `llm.py`, `audit.py`, `report.py`, `cli.py`
- `src/tools`: `generate_samples.py`, `evaluate.py`
- `tests/`: unit and integration tests
- `data/`: `inbox/`, `samples/dev/`, `samples/test/`
- `docs/`: `CALL_FORMAT.md`
- `POLICY.md`, `Dockerfile`, `Makefile`, `requirements.txt`

## Tests
`make test` (runs `pytest -q` offline using `LLM_MODE=mock`).
