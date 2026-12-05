# Yubi Challenge: Problem 4, AI Voice Agent Safety & Invariant Verification

A continuous auditor: new call transcripts (JSON) are stored in SQLite with a unique call_id and judged by a local Llama model against an explicit written policy.

## Prerequisites
Python 3.11, Docker (optional), Ollama with `ollama pull llama3.1:8b` (or set OLLAMA_MODEL).

## One command
```
make run
```
Audits the sample test calls, writes `reports/metrics.json` and `reports/index.html`. If Ollama is not running it falls back to a clearly labeled MOCK mode.
Docker: `docker build -t p4 . && docker run --rm -e OLLAMA_URL=http://host.docker.internal:11434 -v $PWD/reports:/app/reports p4`

## Continuous mode
```
make watch        # then drop call JSON files into data/inbox/
```

## How it works
[Paste the 5-part diagram from 00_GUIDE.md and 3-4 sentences.]

## Policy
Rules R1-R8 are in POLICY.md. Edit it to change what is audited.

## Layout
src/auditor (db, watcher, llm, audit, report, cli), src/tools (generate_samples, evaluate), tests, data, POLICY.md

## Tests
`make test` (uses a mock LLM, runs offline)
