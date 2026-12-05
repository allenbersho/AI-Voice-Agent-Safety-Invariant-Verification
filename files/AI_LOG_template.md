# AI Assistance Audit Log
Tools: [coding agent + model], [Llama model used at runtime]

## Entry format (one per real mistake)
- Commit:
- What I asked:
- What the AI produced (the flaw):
- How I found it:
- Diagnosis and fix, plus the test guarding it:

## Typical mistakes to watch for
- LLM returned PASS with a non-empty violations list.
- JSON parsing broke on extra text around the JSON.
- Duplicate call_id inserted twice (missing PRIMARY KEY handling).
- Llama flagged an agent that only quoted the policy (false positive).
- Agent edited tests to make them pass.
- Sample generator produced calls whose label did not match the content.
