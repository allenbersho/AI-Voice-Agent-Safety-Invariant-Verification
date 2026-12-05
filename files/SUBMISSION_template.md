# Problem 4: AI Voice Agent Safety & Invariant Verification
**Candidate Name:** [Full Name]
**Institution & Roll Identifier:** [College | Roll No]
**GitHub Repository Link:** [URL]
**Target Commit Hash:** [SHA]

## 1. Problem Definition
Voice agents in regulated finance make ~100,000 calls/day; humans cannot review them. The system must continuously audit every call against safety invariants (disclosure, timing, identity, escalation, conduct, honesty, privacy/injection, consent) and never lose, duplicate, or silently pass a call.

## 2. Solution Approach with Use Case
Analyst's view: 1) call JSON lands in inbox, 2) it is stored with a unique id, 3) Llama audits it against POLICY.md, 4) verdict and evidence appear in the dashboard, 5) CRITICAL and uncertain calls form the review list.
Trade-offs: LLM judgment (flexible, handles paraphrase and Hinglish) vs rules (fast, deterministic); chose LLM-first for coverage, code for guarantees. Post-hoc auditing over real-time for accuracy and simplicity.

## 3. User Interface Design
CLI plus one static HTML dashboard: totals, violations by rule/severity, review list with quoted evidence.

## 4. System Architecture & Technical Approach
Watcher -> SQLite (calls) -> LLM auditor (Ollama, [model], temp 0, JSON mode, fixed seed) -> SQLite (audits) -> report. Policy is a versioned plain-text file (hash stored per verdict). Each call is a sequence of turns; each rule is a predicate the LLM evaluates with required quoted evidence.

## 5. Invariants, Concurrency & Edge Conditions
Guaranteed by code: one row per call_id (PRIMARY KEY, duplicates ignored); one audit per call_id; LLM failure, timeout, or invalid JSON => NEEDS_REVIEW (never PASS); PASS with violations is corrected to FLAG; every CRITICAL is in the review list.
Tested: duplicates, restart mid-audit, empty/1-turn/2,000-turn calls, Hinglish, unicode, invalid timezone, LLM timeout, invented rule ids.

## 6. Empirical Benchmarks & Performance Metrics
Environment: [CPU/GPU, RAM, OS, Ollama version, model, quantization].
Data: [N] LLM-generated labeled calls (held-out test), planted-violation rate [x]%. Limitation: synthetic labels created by an LLM.
[Table from metrics.json: per-rule precision, recall.] [Latency avg/p95, calls/s, hours for 100k calls.]
Cost: $0 API; hardware only.

## 7. Trade-Off Analysis & Scalability Limits
Trade-offs: accuracy vs latency (model size); non-determinism mitigated by temperature 0, seed, logging; synthetic vs real data.
At 10x: LLM inference is the bottleneck ([measured s/call]). Remediation: pre-filter tiering, parallel workers/GPU batching, smaller distilled classifier, verdict cache, queue-based ingestion.

## 8. AI Assistance Audit Log
Tools: [Claude Code / ..., Llama via Ollama as runtime judge].
Flaw 1: [what the AI got wrong, how detected, diagnosis, fix]. (Copy from AI_LOG.md.)
