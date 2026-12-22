# ClaimSense – Insurance Claims Triage Copilot

A full-stack, human-in-the-loop Agentic AI capstone for synthetic MOTOR, HOME and TRAVEL insurance claims.

## Stack
- React 19 + TypeScript + Vite
- FastAPI + Pydantic v2
- LangGraph + SQLite checkpointing
- OpenAI GPT-4o-mini (structured narrative exclusion assessment)
- BM25 clause retrieval
- MCP Python SDK / Streamable HTTP server
- PII/injection/output/budget guardrails
- Pytest, Docker Compose

## Quick start (local Python)
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e '.[test]'
cp .env.example .env   # Windows: copy .env.example .env
# Set OPENAI_API_KEY in .env for live LLM assessment
python generate_claims_data.py --seed 42 --claims 60 --out data
uvicorn api.app.main:app --reload --port 8000
```
In another terminal run `cd web && npm install && npm run dev`. Open http://localhost:5173.

## Docker
```bash
cp .env.example .env
# Set OPENAI_API_KEY in .env
python generate_claims_data.py --seed 42 --claims 60 --out data
docker compose build --no-cache
docker compose up -d
docker compose ps -a
```
UI: http://localhost:5173 · API docs: http://localhost:8000/docs · API health: http://localhost:8000/health · MCP health: http://localhost:8001/health (the /mcp endpoint requires a bearer token).

If a dependency download times out during the Docker build, the Dockerfile already configures pip with a 300-second timeout and 10 retries. Retry `docker compose build --no-cache` after checking Docker Desktop network connectivity.

## Agent workflow
`load_claim → screen_input → fraud_check → retrieve_clauses → assess_coverage → apply_business_rules → approval_gate (COVERED/NOT_COVERED) → execute_mcp_action → generate_final_response`.
Two or more fraud indicators route directly to SIU. The graph persists checkpoints by thread ID and resumes at approval using LangGraph `interrupt` / `Command(resume=...)`.

## Security and scope
- Claimant statements are untrusted evidence; PII is redacted before LLM use.
- Fraud, policy dates, document requirements and payouts are deterministic.
- Ground truth is evaluation-only and must not be loaded by runtime API/agent.
- Handler approval is required for COVERED/NOT_COVERED writes.
- No real payments, email/SMS, document upload/OCR, customer self-service or production cloud integration.
- `customers.json` is confidential and never passed to the model.

## Tests and evaluation
```bash
pytest -q
python -m eval.harness --data data
```
The evaluation harness prints measured baseline metrics. Exclusion detection is LLM-dependent, so rule-only baseline accuracy is not the full agent score. Do not report target attainment without running the full evaluation against the generated seed and a separate unseen seed.

## Important implementation note
The MCP server exposes typed tools and token-authenticated Streamable HTTP. The API connects to the MCP Streamable HTTP server using the official Python MCP client. Read/write bearer tokens are enforced at the MCP server boundary; do not expose tokens to the browser. No external payment system is connected.


### MCP Docker hostname security

The MCP server keeps DNS-rebinding protection enabled and explicitly allowlists
`claims-mcp:8001` (the Docker Compose service hostname), localhost, and loopback.
The API connects to `http://claims-mcp:8001/mcp` using the configured bearer token.
Do not remove MCP bearer-token authentication to work around HTTP 421 errors.


## API methods and triage

See [docs/api-methods.md](docs/api-methods.md) for the complete endpoint/method list and PowerShell examples. The triage endpoint is `POST /claims/{claim_id}/triage`; opening that URL directly in a browser sends GET and returns `405 Method Not Allowed` by design. The React app uses `fetch` with POST and reads the Server-Sent Events stream.

The API allows CORS from the local Vite origins `http://localhost:5173` and `http://127.0.0.1:5173`.

## UI refresh and claim routing notes

The refreshed React workspace keeps the open-claims queue in its own vertically scrollable panel, adds search/product filters, shows incident date and claim age when supplied by the API, and presents claim evidence, documents, live agent events, citations and the recommendation in a dedicated assessment panel.

The claims MCP `list_open_claims` summary includes `incident_date`. If an older running container still returns summaries without that field, rebuild the MCP service as well as the web service:

```powershell
docker compose build --no-cache claims-mcp web
docker compose up -d --force-recreate claims-mcp api web
```

The approval gate follows the supplied Hackathon Brief: `COVERED` and `NOT_COVERED` recommendations pause for handler approval before `record_decision` (and, for `COVERED`, `issue_payout`). `REFER_SIU` is routed to the SIU referral action and `NEEDS_INFO` to a document request; neither route issues a payout. The UI makes those paths explicit. Rejections do not write a decision or payout.
