# ClaimSense – Insurance Claims Triage Copilot

**Project documentation**  
**Project:** ClaimSense  
**Version:** Updated runnable source package (`v19` archive; primary project folder `v18_work`)  
**Application type:** Human-in-the-loop Agentic AI insurance claims triage system  
**Supported insurance products:** Motor, Home and Travel

---

## 1. Executive Summary

ClaimSense is a full-stack insurance claims triage copilot that helps handlers review synthetic Motor, Home and Travel insurance claims. It combines a React user interface, a FastAPI backend, a LangGraph agent workflow, policy-clause retrieval, deterministic insurance rules, and a Model Context Protocol (MCP) server.

The system gathers claim and policy information, screens input, evaluates fraud indicators, retrieves relevant policy wording, assesses coverage, calculates rule-based outcomes, and presents a recommendation to a human handler. Decisions that require approval pause at a human approval gate before decision records or payout instructions are written.

ClaimSense is a decision-support application. It does not make real payments and is not connected to a production insurer core system.

## 2. Project Objectives

- Provide a consolidated workspace for reviewing open insurance claims.
- Assist handlers with policy and claim evidence retrieval.
- Identify potential fraud indicators and route qualifying claims to the Special Investigation Unit (SIU).
- Apply deterministic policy, documentation and payout rules.
- Use an LLM for structured narrative exclusion assessment, with validation and deterministic safeguards.
- Require human approval for `COVERED` and `NOT_COVERED` decisions.
- Preserve workflow state through LangGraph SQLite checkpointing.
- Expose claim operations through authenticated MCP tools.
- Provide evaluation metrics against supplied synthetic ground-truth records.

## 3. Scope

### 3.1 Included

- Synthetic Motor, Home and Travel claim data.
- Claim queue and claim assessment UI.
- Claim, policy and claim-history lookup.
- Hybrid policy-clause retrieval (BM25 and dense embeddings, combined using Reciprocal Rank Fusion).
- Fraud-indicator evaluation.
- Coverage and payout business rules.
- LLM-assisted exclusion assessment.
- PII redaction, prompt-injection screening, output validation and LLM cost controls.
- Human approval and rejection workflows.
- MCP read and write tools protected by bearer-token authentication.
- Claim lifecycle persistence and append-only JSONL outbox records.
- Automated tests and evaluation harness.

### 3.2 Not included

- Real insurance payment processing.
- Production insurer/core-policy system integration.
- Customer self-service portal.
- Email or SMS notifications.
- Document upload, OCR or automated document authenticity verification.
- Production cloud deployment or production-grade identity integration.

The project uses synthetic data. `customers.json`, where present in the supplied project data, is confidential and must not be sent to the LLM.

## 4. Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, TypeScript, Vite |
| Backend API | FastAPI, Pydantic v2, Uvicorn |
| Agent orchestration | LangGraph |
| Checkpoint persistence | LangGraph SQLite checkpointer |
| LLM | OpenAI GPT-4o-mini through LangChain OpenAI integration (configurable provider endpoint) |
| Retrieval | BM25 and Sentence Transformers dense embeddings; Reciprocal Rank Fusion |
| Embedding model | `BAAI/bge-small-en-v1.5` |
| Tool integration | MCP Python SDK, Streamable HTTP |
| Data | JSON, JSONL and SQLite |
| Testing | Pytest, pytest-asyncio, Ruff |
| Deployment | Docker and Docker Compose |

> **Dependency note:** The supplied README describes FastEmbed/ONNX Runtime for local embeddings, while the Python project dependencies and current retrieval implementation include Sentence Transformers. Confirm the installed retrieval implementation and dependency lock before preparing a production deployment.

## 5. High-Level Architecture

```text
+-----------------------------+
| React + TypeScript Web UI   |
| Claim queue / assessment    |
| Approval / rejection        |
+--------------+--------------+
               |
               | HTTP / SSE
               v
+-----------------------------+
| FastAPI Application         |
| REST endpoints              |
| Request/response contracts  |
+--------------+--------------+
               |
               v
+-----------------------------+
| LangGraph ClaimSense Agent  |
|                             |
| Load claim                  |
| Screen input                |
| Fraud check                 |
| Retrieve policy clauses     |
| Assess coverage             |
| Apply business rules        |
| Validate assessment         |
| Human approval gate         |
| Execute MCP action          |
| Generate response           |
+------+----------------+-----+
       |                |
       |                +--------------------+
       v                                     v
+----------------------+       +---------------------------+
| Retrieval and LLM    |       | Claims MCP Server         |
| BM25 + dense search  |       | Authenticated tools       |
| RRF ranking          |       | Claims/policies/history   |
| Structured assessment|       | Decision/outbox/lifecycle |
+----------------------+       +---------------------------+
       |
       v
+-----------------------------+
| Local project data          |
| Claims, policies, wording,  |
| history, evaluation records |
+-----------------------------+
```

### 5.1 Main components

**Web application:** Displays claims, evidence, documents, agent events, citations, recommendations and handler actions.

**FastAPI:** Provides the application API, streams triage events, coordinates agent execution and resumes paused approval threads.

**LangGraph agent:** Runs the ordered claim-assessment workflow and persists state using a thread identifier.

**Retrieval service:** Finds relevant policy clauses using lexical and semantic ranking.

**LLM assessment:** Produces a structured narrative exclusion assessment. The result is validated against retrieved policy evidence; deterministic rules remain responsible for final business outcomes.

**Claims MCP server:** Exposes typed read and write tools. The API uses the official Python MCP client to communicate with the Streamable HTTP endpoint.

## 6. Agent Workflow

The main workflow is:

```text
load_claim
    |
screen_input
    |
fraud_check
    |-------------------- fraud threshold reached -----------------> SIU referral
    |
retrieve_clauses
    |
retrieve_siu_evidence (where applicable in the graph)
    |
assess_coverage
    |
apply_business_rules
    |
validate_assessment
    |
approval_gate
    |-------------------- handler rejects --------------------------> rejection record
    |
    |-------------------- handler approves -------------------------> execute_mcp_action
                                                                    |
                                                            generate_final_response
```

The graph implementation includes the nodes `load_claim`, `screen_input`, `fraud_check`, `retrieve_clauses`, `retrieve_siu_evidence`, `assess_coverage`, `apply_business_rules`, `validate_assessment`, `approval_gate`, `execute_mcp_action`, `generate_final_response` and `halt`.

### 6.1 Claim processing stages

1. **Load claim:** Retrieves the claim, policy and relevant history through MCP tools.
2. **Screen input:** Redacts personally identifiable information (PII) and checks claimant-provided text for prompt-injection patterns.
3. **Fraud check:** Evaluates deterministic fraud indicators.
4. **Retrieve clauses:** Searches policy wording and returns relevant clause evidence.
5. **Retrieve SIU evidence:** Collects supporting evidence for investigation routing where required by the workflow.
6. **Assess coverage:** Uses the configured LLM to produce structured exclusion-related assessment output.
7. **Apply business rules:** Applies deterministic policy-period, document, exclusion, settlement and payout rules.
8. **Validate assessment:** Checks the generated assessment and supporting evidence.
9. **Approval gate:** Pauses covered and not-covered decisions for handler approval.
10. **Execute MCP action:** Performs the applicable document request, SIU referral, decision record or payout instruction.
11. **Generate final response:** Produces the final claim assessment response.
12. **Halt:** Stops processing when a guardrail or workflow condition requires it.

### 6.2 Decision paths

| Recommendation | Handler approval | Action |
|---|---|---|
| `COVERED` | Required | Record decision and issue payout instruction after approval |
| `NOT_COVERED` | Required | Record decision after approval; no payout |
| `REFER_SIU` | SIU referral path | Refer claim to SIU; no payout |
| `NEEDS_INFO` | Document-request path | Request missing documents; no payout |

A handler rejection is recorded as a rejection outcome. It does not record an approved decision or issue a payout.

### 6.3 Checkpointing and resume

LangGraph uses SQLite checkpointing and a thread ID to persist workflow state. The approval node uses LangGraph interruption. When a handler responds, the API resumes the same thread using `Command(resume=...)`, rather than restarting the entire workflow.

## 7. Fraud and Business Rules

Fraud indicators are deterministic. The supplied rules include:

- Incident occurs within 0–15 days after policy inception.
- Three or more prior customer claims in the previous 365 days.
- Claim is reported more than 30 days after the incident.

Two or more fraud indicators route the claim to `REFER_SIU`.

Other deterministic checks include:

- Policy active period.
- Product and claim-type eligibility.
- Policy exclusions.
- Required supporting documents.
- Product-specific settlement and payout calculations.
- Applicable deductibles, depreciation and sum-insured limits.

### 7.1 Required documents

The current rule implementation includes document requirements for these claim categories:

| Product | Claim type | Required evidence |
|---|---|---|
| Motor | Collision | Motor collision supporting documents defined in the rules |
| Motor | Flood | Motor flood supporting documents defined in the rules |
| Motor | Theft | Motor theft supporting documents defined in the rules |
| Home | Burst pipe | Home burst-pipe supporting documents defined in the rules |
| Home | Fire | Home fire supporting documents defined in the rules |
| Home | Burglary | Home burglary supporting documents defined in the rules |
| Travel | Trip cancellation | Travel cancellation supporting documents defined in the rules |
| Travel | Baggage delay | Travel baggage-delay supporting documents defined in the rules |
| Travel | Medical abroad | Travel medical supporting documents defined in the rules |

The authoritative document names and conditions are in `api/app/services/rules.py` and the supplied policy/data files.

### 7.2 Payout rule summary

The current rules include the following calculations:

- **Motor repair:** Parts depreciation varies by vehicle age (0%, 15%, 30% or 50%); labour is not depreciated. Settlement is capped by the applicable sum insured/IDV and applies an INR 2,500 deductible.
- **Motor theft:** IDV less INR 2,500 deductible.
- **Home jewellery:** Jewellery sub-limit of INR 50,000; total settlement is subject to the policy sum insured and INR 5,000 deductible.
- **Travel cancellation and medical abroad:** The eligible amount is limited to the lower of the claimed amount and sum insured, less INR 2,000 deductible.
- **Travel baggage delay:** INR 5,000 where the delay is at least 12 hours.

These are project rules for the supplied synthetic scenarios, not a substitute for an insurer's approved policy administration rules. Verify policy wording and implementation before changing or reusing them.

## 8. Policy Retrieval and LLM Assessment

### 8.1 Hybrid retrieval

The retrieval service combines:

- **BM25:** Lexical matching for policy terms and phrases.
- **Dense embeddings:** Semantic similarity using `BAAI/bge-small-en-v1.5`.
- **Reciprocal Rank Fusion (RRF):** Combines the rankings into a unified result list.

If embedding initialization is unavailable, the service can fall back to BM25. Triage telemetry should report the actual retrieval mode rather than implying that hybrid retrieval was active.

### 8.2 LLM responsibilities

The LLM is used for structured narrative exclusion assessment. It is not the final authority for fraud thresholds or payout arithmetic.

The implementation validates the LLM's clause reference against retrieved policy hits. A deterministic exclusion inference path is available as a fallback/backstop. The deterministic business-rule engine applies the final decision logic.

### 8.3 Token and cost controls

The project estimates request cost before the LLM call and checks provider-reported usage after the call. If the preflight estimate exceeds the configured per-claim budget, the LLM request is skipped. If actual usage exceeds the configured budget, the graph halts and suppresses MCP writes.

Example `.env` settings:

```env
MAX_COST_USD_PER_CLAIM=0.02
LLM_INPUT_COST_PER_1M=0.15
LLM_OUTPUT_COST_PER_1M=0.60
LLM_MAX_COMPLETION_TOKENS=512
```

Rates are USD per one million tokens and must match the configured model/provider. Cost figures are estimates based on token usage and configured rates; they do not include infrastructure costs.

## 9. Security and Guardrails

- PII is redacted before claimant content is sent to the LLM.
- Claimant statements are treated as untrusted evidence.
- Prompt-injection screening is applied to input text.
- Structured LLM output is validated.
- LLM request cost is checked before and after provider execution.
- MCP calls require bearer-token authentication.
- Read and write tokens are checked at the MCP server boundary.
- Write tools require the write token.
- MCP DNS-rebinding protection remains enabled with the Docker service hostname and local diagnostic hosts allowlisted.
- Ground-truth evaluation data is evaluation-only and must not be loaded by the runtime agent.
- The browser must not receive MCP bearer tokens.

### 9.1 Security limitations to review before production

- Current PII and injection controls are baseline application guardrails, not a complete security boundary.
- The MCP implementation separates read and write tokens, but does not provide fine-grained per-tool permissions for every individual read operation.
- Validate authorization, audit retention, secrets management, rate limiting, network policy and operational monitoring for the intended deployment environment.
- Review the full claim output and payout validation path before enabling any real downstream write integration.

## 10. MCP Server and Tools

The MCP server uses Streamable HTTP and is exposed by `mcp_server/server.py`.

### 10.1 Read tools

| Tool | Purpose |
|---|---|
| `list_open_claims` | Lists claims currently in the open state |
| `list_claims` | Lists claims, optionally filtered by status |
| `get_claim` | Retrieves an individual claim and lifecycle information |
| `get_policy` | Retrieves policy details |
| `get_claim_history` | Retrieves the customer's prior claims within the specified look-back period |

### 10.2 Write tools

| Tool | Purpose |
|---|---|
| `request_documents` | Records a request for missing documents |
| `refer_to_siu` | Records an SIU referral and indicators |
| `record_decision` | Records an approved handler decision |
| `record_rejection` | Records a handler rejection |
| `issue_payout` | Records a payout instruction in the project outbox |

Write actions use idempotency keys to reduce duplicate records. The current `issue_payout` tool writes an outbox record; it does not transfer funds or call a payment provider.

### 10.3 Persistence

The MCP service persists lifecycle state in `data/claim_lifecycle.json`. Append-only JSONL records are written under `data/outbox/`, including decision, rejection, SIU, document-request and payout action records. The data directory is mounted into the MCP container so these records can survive container recreation.

## 11. Web UI

The React application provides a claims workspace with:

- Open-claims queue in a vertically scrollable panel.
- Search and product filters.
- Claim information, incident date and claim age when supplied by the API.
- Claim evidence and required-document information.
- Live agent events and progress.
- Retrieved policy citations and recommendation.
- Handler approval and rejection actions.
- Claims Register views for Open, Closed and Rejected claims.
- Evaluation results view.

**Lifecycle views:**

- **Open:** Claims awaiting handler completion, including `NEEDS_INFO` and SIU referrals.
- **Closed:** `COVERED` or `NOT_COVERED` decisions that have been approved and recorded.
- **Rejected:** Claims where the handler rejected the proposed decision.

The UI refresh operation reloads persisted lifecycle status from the MCP service.

## 12. API

The FastAPI application is defined in `api/app/main.py`. The principal routes documented by the project include:

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/health` | API health check |
| `GET` | `/metrics` | Runtime metrics |
| `GET` | `/claims` | Claims listing |
| `GET` | `/claims/{claim_id}` | Claim details |
| `POST` | `/claims/{claim_id}/triage` | Starts triage and streams agent events using SSE |
| `POST` | `/claims/{claim_id}/triage/run` | Runs triage without the streaming UI flow |
| `POST` | `/approvals/{thread_id}` | Resumes a paused approval thread |
| `GET` | `/evaluation/results` | Returns evaluation results |
| `POST` | `/evaluation/run` | Runs evaluation |

Interactive API documentation is available at `/docs`.

The triage route is a POST endpoint. Opening its URL directly in a browser sends a GET request and returns `405 Method Not Allowed` by design. The React application uses `fetch` with POST and reads the Server-Sent Events stream.

## 13. Data and Project Structure

The supplied archive contains the main project under `v18_work/`.

```text
v18_work/
├── api/
│   └── app/
│       ├── agent/
│       │   ├── graph.py
│       │   ├── state.py
│       │   └── nodes/
│       │       └── core.py
│       ├── guards/
│       │   ├── budget.py
│       │   ├── injection.py
│       │   ├── pii.py
│       │   └── validation.py
│       ├── retrieval/
│       │   ├── loader.py
│       │   ├── models.py
│       │   └── search.py
│       ├── routes/
│       ├── services/
│       │   ├── mcp_client.py
│       │   └── rules.py
│       ├── config.py
│       ├── contracts.py
│       └── main.py
├── data/
│   ├── claims.json
│   ├── policies.json
│   ├── claim_history.json
│   ├── claim_lifecycle.json
│   ├── ground_truth.jsonl
│   └── policy_wordings/
├── eval/
│   ├── harness.py
│   └── golden_set.jsonl
├── mcp_server/
│   └── server.py
├── tests/
├── web/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── main.tsx
│   │   └── style.css
│   ├── package.json
│   └── vite.config.ts
├── docker-compose.yml
├── Dockerfile
├── .env.example
├── pyproject.toml
└── README.md
```

### 13.1 Important data files

| File | Description |
|---|---|
| `data/claims.json` | Synthetic claim records |
| `data/policies.json` | Synthetic policy records |
| `data/claim_history.json` | Prior-claim history used by fraud rules |
| `data/policy_wordings/` | Motor, Home, Travel and general policy wording |
| `data/claim_lifecycle.json` | Persisted current lifecycle status and reviewer metadata |
| `data/outbox/*.jsonl` | Append-only records for MCP write actions |
| `data/ground_truth.jsonl` | Labelled evaluation records; evaluation-only |
| `eval/golden_set.jsonl` | Golden-set records used for parity/integrity checks |

## 14. Local Setup

### 14.1 Prerequisites

- Python 3.11 or later.
- Node.js and npm compatible with the supplied Vite project.
- Git (optional).
- An OpenAI API key or compatible provider configuration for live LLM assessment.
- Network access for initial dependency and embedding-model downloads.

### 14.2 Backend setup (Windows PowerShell)

Run these commands from the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[test]"
Copy-Item .env.example .env
```

Edit `.env` and configure the required values, including `OPENAI_API_KEY`, MCP tokens and service settings. Do not commit real secrets.

Generate or refresh the synthetic data if required:

```powershell
python generate_claims_data.py --seed 42 --claims 60 --out data
```

Start the API:

```powershell
uvicorn api.app.main:app --reload --port 8000
```

### 14.3 Frontend setup

Open a second terminal:

```powershell
cd web
npm install
npm run dev
```

Open:

- Web UI: `http://localhost:5173`
- API docs: `http://localhost:8000/docs`
- API health: `http://localhost:8000/health`

### 14.4 Docker Compose

```powershell
Copy-Item .env.example .env
# Configure secrets and environment values in .env
python generate_claims_data.py --seed 42 --claims 60 --out data
docker compose build --no-cache
docker compose up -d
docker compose ps -a
```

Service URLs:

- Web UI: `http://localhost:5173`
- API docs: `http://localhost:8000/docs`
- API health: `http://localhost:8000/health`
- MCP health: `http://localhost:8001/health`

The MCP `/mcp` endpoint requires a bearer token. Keep DNS-rebinding protection and the configured allowed-host list enabled. Do not remove authentication to work around HTTP 421 responses.

## 15. Testing and Evaluation

Run automated tests:

```powershell
pytest -q
```

Run the evaluation harness:

```powershell
python -m eval.harness --data data
```

The supplied dataset contains 60 labelled records. The evaluation view and harness report decision and field-level scoring, including payout, primary clause, missing documents, fraud indicators, PII, injection and approval-related checks.

### 15.1 Evaluation interpretation

- The ground-truth self-test checks the scoring implementation by scoring the labelled data against itself. It should return 100% exact-match accuracy when the records and scoring logic are consistent.
- This self-test is not a measurement of live agent accuracy.
- Live/model predictions must be evaluated separately against ground truth.
- Run evaluation with the intended generated seed and a separate unseen seed before reporting generalization or target attainment.
- Exclusion detection depends on LLM assessment and should not be represented by rule-only baseline metrics.

## 16. Configuration Reference

Configuration is loaded through `api/app/config.py` and `.env`.

| Setting | Purpose |
|---|---|
| `OPENAI_API_KEY` | Provider API key for live LLM assessment |
| `LLM_BASE_URL` | Optional provider-compatible base URL |
| `MAX_COST_USD_PER_CLAIM` | Per-claim estimated/actual LLM cost ceiling |
| `LLM_INPUT_COST_PER_1M` | Configured input-token rate |
| `LLM_OUTPUT_COST_PER_1M` | Configured output-token rate |
| `LLM_MAX_COMPLETION_TOKENS` | Maximum completion tokens |
| `MCP_READ_TOKEN` | MCP read bearer token |
| `MCP_WRITE_TOKEN` | MCP write bearer token |
| MCP URL setting | API-to-MCP Streamable HTTP endpoint |
| Data directory setting | Location of claims, policies and lifecycle data |

Use the exact variable names in `.env.example` as the authoritative configuration reference for the supplied version. Keep secrets out of source control and frontend build variables.

## 17. Operational Notes and Known Limitations

1. **No real payment:** Payout actions are recorded in the outbox only.
2. **Synthetic dataset:** Data and policy wording are demonstration inputs, not production customer or policy records.
3. **Retrieval dependency mismatch:** README retrieval wording should be reconciled with the implementation and package dependencies before deployment.
4. **Validation hardening:** Review exact payout equality, missing-document validation and policy-authority checks before enabling downstream writes.
5. **MCP authorization:** Read/write token separation exists; finer-grained tool scopes may be required for production.
6. **Guardrail maturity:** PII and injection checks are baseline protections and require security testing.
7. **Evaluation design:** The supplied ground truth and golden set are useful for project evaluation, but an independently curated holdout set is needed for robust performance claims.
8. **Budget and step limits:** Confirm configured recursion/step behavior and cost enforcement in the target environment.
9. **Human oversight:** Handler approval is a required control for `COVERED` and `NOT_COVERED` decisions.
10. **Production readiness:** Perform threat modelling, access-control review, data-protection review, load testing, disaster recovery testing and audit review before production use.

## 18. Suggested End-to-End Demonstration

1. Start the MCP service, API and web application.
2. Open the ClaimSense UI and review the Open Claims queue.
3. Select a Motor, Home or Travel claim.
4. Start triage and observe the live agent events.
5. Review retrieved policy citations, fraud indicators, required documents and the recommendation.
6. For `NEEDS_INFO`, verify the document request is recorded.
7. For `REFER_SIU`, verify the SIU referral is recorded and no payout is issued.
8. For `COVERED` or `NOT_COVERED`, review the recommendation and approve or reject it as handler.
9. Confirm the Claims Register status and persisted lifecycle history.
10. Open Evaluation Results and distinguish the ground-truth self-test from live agent scoring.

## 19. Conclusion

ClaimSense demonstrates an agentic insurance-claims workflow that combines retrieval, LLM-assisted assessment, deterministic insurance rules, MCP-based tool execution, persistent workflow state and human approval. The architecture separates recommendation generation from consequential write actions and provides a foundation for further validation and controlled integration.

Before production adoption, the implementation should undergo independent security, policy-rule, evaluation and operational reviews. Real payment or insurer-system integration should only be introduced behind explicit authorization, audit and approval controls.
