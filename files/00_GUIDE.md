# Simple Version: LLM Voice-Agent Auditor (read first)

## 1. What it does
Voice-agent call transcripts arrive as JSON files. The system saves each one in a database with a unique call_id, asks a free Llama model to audit it against our written policy, and saves the verdict. You see results in a dashboard and a review list. It runs continuously: drop a new JSON in `inbox/` and it gets audited within seconds.

## 2. Architecture (only 5 parts)
```
 inbox/ (new call JSON files)
    |
    v
 [1 WATCHER]  picks up new files every 2 s, validates JSON shape
    |
    v
 [2 DATABASE: SQLite]  table calls(call_id UNIQUE, transcript, status)
    |   status: PENDING -> DONE   (same call_id twice = ignored, so audited exactly once)
    v
 [3 AUDITOR]  builds prompt = POLICY.md + transcript  -> Llama (temperature 0, JSON output)
    |          bad/empty/unparseable output -> verdict "NEEDS_REVIEW" (never PASS)
    v
 [4 DATABASE]  table audits(call_id, verdict, violations_json, model, prompt_version)
    |
    v
 [5 REPORT]  CLI + HTML dashboard: counts, violations by rule, review list (all CRITICAL)
```

## 3. The LLM and the policy
- LLM: free Llama run locally with **Ollama** (suggest `llama3.1:8b`, or `llama3.2:3b` for weak laptops). Free, no API key. Alternative: Groq free tier (same code, different URL).
- The rules the LLM checks live in `POLICY.md` (8 rules, R1-R8). It is plain English. To change what is audited, edit that file. Nothing else.
- The LLM must answer in strict JSON: verdict, violations (rule, severity, turn number, evidence quote).
- Settings that keep it stable: temperature 0, fixed seed, versioned policy, JSON output mode.

## 4. Why "simple" is still defensible
- Exactly-once and fail-safe are done by the database + code, not by the LLM, because an LLM cannot be trusted for those.
- Everything about *judging the conversation* is done by the LLM.
- Honest limit to state in your defense: LLM output is not 100% deterministic, so we fix settings, log model + policy version, and measure accuracy.

## 5. Test data (still needed, but the LLM makes it)
You need calls with known answers to measure accuracy. A script asks Llama to write fake calls: some clean, some with a requested violation ("write a call where the agent threatens the customer"). Each file stores the `expected` label. Generated once, saved in `data/samples/`, committed. Split: `dev/` (use while building) and `test/` (use only for final numbers).

## 6. What you report (all measured, never invented)
- Accuracy on `test/`: per rule precision and recall, plus overall.
- Time per call, calls per second, and projection to 100,000/day (≈1.2 calls/s).
- Cost: $0 with local Llama; note the hardware.
- 10x scale: where it breaks (LLM speed) and the fix (see UPGRADES.md).

## 7. Plan
Base version (this kit): ~6-8 hours with the agent. Then add upgrades from `UPGRADES.md` one at a time.

## 8. Files
CLAUDE.md (copy to repo root) | POLICY.md (copy to repo root) | PROMPTS.md (paste in order) | UPGRADES.md (after base works) | README_template.md | SUBMISSION_template.md | AI_LOG_template.md

## 9. Setup you do once
1. Install Ollama, run `ollama pull llama3.1:8b`.
2. Install Python 3.11, git, Docker (Docker optional until the end).
3. Confirm with your coordinator that the PDF's template leftovers ("Problem 7", "Problem 10") change nothing for Problem 4.
