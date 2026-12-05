# Problem 4: AI Voice Agent Safety & Invariant Verification
**Candidate Name:** [Full Name]
**Institution & Roll Identifier:** [College | Roll No]
**GitHub Repository Link:** [URL]
**Target Commit Hash:** a9853ca

## 1. Problem Definition
Voice agents in regulated finance make ~100,000 calls/day; humans cannot review them. The system must continuously audit every call against safety invariants (disclosure, timing, identity, escalation, conduct, honesty, privacy/injection, consent) and never lose, duplicate, or silently pass a call.

## 2. Solution Approach with Use Case
Analyst's view: 1) call JSON lands in `data/inbox/`, 2) it is stored in SQLite with a unique `call_id`, 3) local Llama audits it against `POLICY.md`, 4) verdict and evidence appear in `reports/index.html`, 5) `CRITICAL` and `NEEDS_REVIEW` calls form the review list.
Trade-offs: LLM judgment (flexible, handles paraphrase and Hinglish) vs deterministic rules (fast, brittle); chose LLM-first for coverage, code for guarantees. Post-hoc auditing over real-time for accuracy and simplicity.

## 3. User Interface Design
CLI (`watch`, `audit-file`, `report`, `run`) plus one self-contained static HTML dashboard (`reports/index.html`): totals, `PASS`/`FLAG`/`NEEDS_REVIEW` counts, violations by rule and severity, and a review list with quoted evidence.

## 4. System Architecture & Technical Approach
Watcher -> SQLite (`calls`) -> LLM auditor (Ollama `/api/chat`, `llama3.1:8b` default, temperature 0, JSON mode, seed 42, 60 s timeout) -> SQLite (`audits`) -> report. `POLICY.md` is a versioned plain-text file whose SHA-256 prefix (8 chars) is stored per verdict alongside `model` and `latency_ms`.

## 5. Invariants, Concurrency & Edge Conditions
Guaranteed by code: one row per `call_id` (`PRIMARY KEY`, `INSERT OR IGNORE`); one audit per `call_id`; `IN_PROGRESS` calls are recovered to `PENDING` on restart; LLM failure, timeout, unknown rule ID, or invalid JSON (after 2 retries) => `NEEDS_REVIEW` (never `PASS`); `PASS` with non-empty violations is corrected to `FLAG`; every `CRITICAL` and `NEEDS_REVIEW` call appears in the review list.
Tested (32 passing tests in `pytest -q` under `LLM_MODE=mock`): duplicates, crash/restart mid-audit, empty/1-turn/2,000-turn calls, Hinglish, Unicode, missing optional fields, invalid timezone, LLM timeout, invented rule IDs, and `PASS`-with-violations correction.

## 6. Empirical Benchmarks & Performance Metrics
Environment: Windows, Python 3.11.9, Docker (`python:3.11.9-slim`), Ollama (`llama3.1:8b` configured; unreachable during offline run, so `cli.py run` executed in `MOCK` fallback mode).
Data (`reports/metrics.json`): `total_calls = 0` in `data/samples/test` (no synthetic sample files generated yet).
Measured values from `reports/metrics.json`:
- Overall verdict accuracy: `0.0` (`0.00%`)
- Per-rule `R1`–`R8`: `tp = 0`, `fp = 0`, `fn = 0`, `precision = 0.0`, `recall = 0.0`
- Latency: `avg = 0.0 ms`, `p95 = 0.0 ms`
- Throughput: `wall_seconds = 0.0098`, `calls_per_second = 0.0`, `projected_100k_seconds = null`, `projected_100k_hours = null`
Cost: \$0 API; local hardware only.

## 7. Trade-Off Analysis & Scalability Limits
Trade-offs: accuracy vs latency (model size); non-determinism mitigated by temperature 0, fixed seed, and policy/model logging; synthetic vs real call data.
At 10x scale: LLM inference is the bottleneck. Remediation: deterministic pre-filter tiering, parallel workers/GPU batching, smaller distilled classifier, verdict cache, and queue-based ingestion.

## 8. AI Assistance Audit Log
Tools: Antigravity coding agent, Ollama (`llama3.1:8b` configured as runtime judge).
See `AI_LOG.md` for ongoing defect tracking.
