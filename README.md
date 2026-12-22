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


## Claim lifecycle and review history

Claim approval and rejection outcomes are persisted by the claims MCP service. `data/claim_lifecycle.json` stores the current lifecycle status and reviewer metadata, while `data/outbox/record_decision.jsonl` and `data/outbox/record_rejection.jsonl` retain the append-only audit records. The full data directory is mounted into the MCP container so these records survive container recreation.

The Claims Register supports three views: **Open** (awaiting handler completion, including NEEDS_INFO and SIU referrals), **Closed** (COVERED or NOT_COVERED decisions approved and recorded), and **Rejected** (handler rejected the proposed decision). Refresh reloads the persisted status from MCP.

## Evaluation results in the ClaimSense UI

Use **Evaluation results** in the left navigation. The API endpoint `GET /evaluation/results` reads the evaluation-only `data/ground_truth.jsonl` file and validates it against `eval/golden_set.jsonl`.

The evaluation view reports:
- Number of labelled cases (the supplied dataset currently contains 60, exceeding the 20-case requirement).
- Exact-record and per-field scoring for decision, payout, primary clause, missing documents, fraud indicators, PII, injection and approval requirement.
- Decision distribution.
- A mandatory self-test that scores `ground_truth.jsonl` against itself. This must return 100% exact-match accuracy; a failure is surfaced as a failed acceptance check.
- Golden-set parity against the ground-truth records.

Run the evaluator locally from the project root:

```powershell
python -m eval.harness --data data
python -c "from pathlib import Path; from eval.scoring import evaluate_ground_truth; import json; print(json.dumps(evaluate_ground_truth(Path('data')), indent=2))"
```

The self-test is a scoring-function integrity check, not a claim that the live agent achieves 100% decision accuracy. Live/model predictions must be scored separately against the held-out ground truth to measure actual model quality.

## Hybrid policy retrieval

Policy clauses are retrieved using **hybrid search**: BM25 lexical ranking plus
local dense embeddings from the open-source `BAAI/bge-small-en-v1.5` model via
FastEmbed/ONNX Runtime. The two rankings are combined with Reciprocal Rank Fusion
(RRF). Embedding inference is local; no policy text is sent to a hosted embedding
provider. On first startup, FastEmbed downloads the model, so the API needs network
access. If model initialization fails, the service reports BM25 fallback in triage
telemetry rather than claiming hybrid retrieval is active.

### LLM token and cost budget

ClaimSense records prompt/completion tokens from the provider response and estimates per-call USD cost. The per-claim limit is enforced using a preflight estimate (before sending the LLM request) and an actual-usage check (before any MCP action). If the estimated cost is above the limit, the LLM request is skipped. If provider-reported actual cost is above the limit, the graph halts and suppresses all writes.

Configure these values in `.env` (rates are USD per one million tokens and must match the selected model/provider):

```env
MAX_COST_USD_PER_CLAIM=0.02
LLM_INPUT_COST_PER_1M=0.15
LLM_OUTPUT_COST_PER_1M=0.60
LLM_MAX_COMPLETION_TOKENS=512
```

The defaults are for the project's `gpt-4o-mini` configuration. If `LLM_BASE_URL` points to another provider, update both token rates to that provider's published prices. Cost is an estimate based on provider-reported token usage and configured rates; it excludes non-LLM infrastructure costs. The evaluation response reports total, average and maximum cost, and each claim's token counts, cost and budget status.
