# Upgrades after the base works (do one at a time, each is a small prompt)

| # | Upgrade | Why it matters | Prompt to give the agent |
|---|---|---|---|
| U1 | Cheap pre-filter (tiering) | At 100k calls/day an LLM on every call is slow. Quick keyword/time checks run first; LLM runs on all calls only if you must, else on suspicious + 5% sample | "Add a pre-filter: deterministic checks for R1 (AI+recording words in first 15 s), R2 (time/DNC). Only calls with a suspicion signal, or a hash-based 5% sample, go to the LLM. Report recall of tiered vs LLM-on-everything on data/samples/test." |
| U2 | Parallel workers | Raise throughput | "Add a --workers N option using a thread pool; claim rows atomically so no call is audited twice. Test with 8 workers." |
| U3 | Self-consistency for CRITICAL | Reduce LLM randomness | "For any CRITICAL flag, re-audit once more with a different seed; keep only if both agree, otherwise mark confidence low and send to review." |
| U4 | Fleet drift monitor | Aggregate invariant: escalation rate suddenly drops | "Every 500 audits compare violation rate per rule to the previous baseline using a two-proportion z-test; write alerts to the dashboard." |
| U5 | Second LLM judge or bigger model | Accuracy | "Add OLLAMA_MODEL_STRONG used only for low-confidence or CRITICAL cases." |
| U6 | Few-shot examples in the policy | Accuracy | "Add 4 short examples (clean, polite threat, injection refused, missing disclosure) to POLICY.md as policy v2; compare metrics v1 vs v2 on dev." |
| U7 | Live webhook | Real continuous input | "Add POST /calls using http.server that saves the JSON to inbox." |
| U8 | Batch + queue for 10x | Scale story for the defense | "Document, with measured numbers, how batching and a message queue would reach 10x throughput." |
| U9 | Cache | Don't re-audit identical transcripts | "Cache verdicts by hash(transcript + policy_version)." |
| U10 | Real-time hook | Interrupt a bad call | "Expose audit_partial(call_so_far) for the CRITICAL rules R1, R3, R5, R7 only." |

Rule: after every upgrade rerun `make eval` and keep the before/after numbers. Those comparisons are great material for SUBMISSION.md section 6 and the defense.
