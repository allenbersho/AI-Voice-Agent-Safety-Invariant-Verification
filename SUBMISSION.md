# Problem 4: AI Voice Agent Safety & Invariant Verification
- **Candidate Name:** Allen Bersho A P
- **Institution & Roll Identifier:** Vellore Institute of Technology, chennai | 23BRS1318
- **GitHub Repository Link:** https://github.com/allenbersho/AI-Voice-Agent-Safety-Invariant-Verification
- **Target Commit Hash:** 067b0ea08c961994100d24fb19eddf2a7295201e

## 1. Problem Definition
Voice agents in regulated finance make ~100,000 calls/day; humans cannot review them. The system must continuously audit every call against safety invariants (disclosure, timing, identity, escalation, conduct, honesty, privacy/injection, consent) and never lose, duplicate, or silently pass a call.

## 2. Solution Approach with Use Case
Analyst's view: 1) call JSON lands in `data/inbox/` or is uploaded via the FastAPI dashboard, 2) it is stored in SQLite with a unique `call_id`, 3) the LLM audits it against `POLICY.md`, 4) verdict and evidence appear in the dashboard, 5) `CRITICAL` and `NEEDS_REVIEW` calls form the review list.
Trade-offs: LLM judgment (handles paraphrase and Hinglish) vs deterministic rules (fast, brittle); chose LLM-first for coverage, code for guarantees. Post-hoc auditing over real-time for accuracy and simplicity.

## 3. User Interface Design
CLI (`watch`, `audit-file`, `report`, `run`, `serve`), a static HTML dashboard (`reports/index.html`), and a FastAPI + HTML/CSS/JS web app (`src/auditor/web.py`) with live drag-and-drop JSON upload and 3-second polling: totals, `PASS`/`FLAG`/`NEEDS_REVIEW` counts, violations by rule/severity, and a review list with quoted evidence.

## 4. System Architecture & Technical Approach
Watcher / FastAPI upload -> SQLite (`calls`) -> LLM auditor (Ollama `/api/chat` or Groq `/chat/completions`, temperature 0, JSON mode, seed 42, 60 s timeout) -> SQLite (`audits`) -> report. `POLICY.md` is a versioned plain-text file whose SHA-256 prefix (8 chars) is stored per verdict alongside `model` and `latency_ms`.

## 5. Invariants, Concurrency & Edge Conditions
Guaranteed by code: one row per `call_id` (`PRIMARY KEY`, `INSERT OR IGNORE`); one audit per `call_id`; `IN_PROGRESS` calls are recovered to `PENDING` on restart; LLM failure, timeout, unknown rule ID, or invalid JSON (after 2 retries) => `NEEDS_REVIEW` (never `PASS`); `PASS` with non-empty violations is corrected to `FLAG`; every `CRITICAL` and `NEEDS_REVIEW` call appears in the review list.
Tested (35 passing tests in `pytest -q` under `LLM_MODE=mock`): duplicates, crash/restart mid-audit, empty/1-turn/2,000-turn calls, Hinglish, Unicode, missing optional fields, invalid timezone, LLM timeout, invented rule IDs, `PASS`-with-violations correction, and FastAPI upload/dedup.

## 6. Empirical Benchmarks & Performance Metrics
Environment: Windows 11, Python 3.11.9, Groq API (`openai/gpt-oss-20b`), `policy_version = 5d1672a1` (Docker `python:3.11.9-slim` with local Ollama or `MOCK` fallback).
Data (`reports/metrics.json`): `total_calls = 3` synthetic labeled calls in `data/samples/test` (`1` clean `PASS`, `2` planted `FLAG` covering `R1`, `R3`, `R5`; `0` planted instances for `R2`, `R4`, `R6`, `R7`, `R8`). Limitation: small synthetic sample set.
Measured values from `reports/metrics.json`:
- Overall verdict accuracy: `1.0` (`100.00%`)
- `R1`: `tp=1, fp=0, fn=0, precision=1.0, recall=1.0`
- `R3`: `tp=1, fp=0, fn=0, precision=1.0, recall=1.0`
- `R5`: `tp=1, fp=0, fn=0, precision=1.0, recall=1.0`
- `R2, R4, R6, R7, R8`: `tp=0, fp=0, fn=0, precision=0.0, recall=0.0` (not in sample set)
- Latency: `avg = 931.38 ms`, `p95 = 1062.62 ms`
- Throughput: `wall_seconds = 2.8394`, `calls_per_second = 1.0566`, `projected_100k_seconds = 94646.9`, `projected_100k_hours = 26.29`
Cost: \$0 with local Ollama or Groq free tier.

## 7. Trade-Off Analysis & Scalability Limits
Trade-offs: accuracy vs latency (model size); non-determinism mitigated by temperature 0, fixed seed, and policy/model logging; synthetic vs real call data.
At 10x scale: LLM inference (`~0.93 s/call`) is the bottleneck. Remediation: deterministic pre-filter tiering, parallel workers/GPU batching, smaller distilled classifier, verdict cache, and queue-based ingestion.

## 8. AI Assistance Audit Log
Tools: Antigravity coding agent; Groq (`openai/gpt-oss-20b`) / Ollama (`llama3.1:8b`) as runtime judge.
Flaw 1 (`db.py`): `counts()` initialized `"FAIL"` instead of `"FLAG"`, causing `KeyError: 'FLAG'` in `report.py` (`test_cli_audit_file_and_report`). Fix: initialized `"FLAG": 0` in `counts()`.
Flaw 2 (`llm.py`): `get_model_name()` defaulted to `llama-3.1-8b-instant` (returning `404` on Groq) and read `.env` during `LLM_MODE=mock` tests. Fix: switched default to `openai/gpt-oss-20b` and isolated mock mode from `.env` (details in `AI_LOG.md`).
