# ClaimSense rebuild notes

This rebuild addresses the startup/build issues seen in the previous package.

## Fixes
- Repaired `api/app/main.py`: removed literal `\n` characters that caused a Python `SyntaxError` during API startup.
- Kept the MCP diagnostic logging and made the claim-detail error log identify the correct MCP operation.
- Updated the root Dockerfile to use pip download timeout 300 seconds and 10 retries to tolerate transient PyPI network delays.
- Ensured the `data/outbox` and `data/policy_wordings` directories exist in the package.
- Kept MCP bearer-token authentication enabled. The `/mcp` endpoint is not intended to be opened directly in a browser; use `/health` for a browser health check.

## Validation performed for this rebuild
- Python compile check passed for `api` and `mcp_server`.
- Unit tests: `7 passed`.
- JSON parsing passed for claims, policies, and claim history.
- Included claim data contains 60 open claims.

Docker image build and end-to-end container startup were not run in this environment.

## Windows startup
From PowerShell in the extracted `claimsense_project` folder:

```powershell
Copy-Item .env.example .env -ErrorAction SilentlyContinue
docker compose down
docker compose build --no-cache
docker compose up -d
docker compose ps -a
curl.exe http://localhost:8000/health
curl.exe http://localhost:8000/claims
```

Set `OPENAI_API_KEY` in `.env` before running LLM-based claim triage. The claims queue and deterministic endpoints can be checked independently of the LLM key.

## v18 – Enterprise UI and visible triage cost budget

- Modernized the web UI typography to Inter/Manrope with a larger, more consistent enterprise-scale type system, refined navigation, spacing, controls, surfaces, and responsive layouts.
- Added a per-claim AI usage budget panel directly in the selected claim's triage workspace, next to the Start Triage workflow.
- The panel reads model name, per-million input/output token rates, and `MAX_COST_USD_PER_CLAIM` from `/metrics`.
- After a triage run, the panel displays provider-reported token usage, calculated USD cost, remaining budget, budget status, and a usage meter. If the budget is exceeded, it displays a warning that downstream MCP writes are blocked.
- Backend budget enforcement and token accounting are unchanged from v17.
