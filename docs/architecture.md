# ClaimSense architecture

React 19 / TypeScript communicates with FastAPI. FastAPI invokes a compiled LangGraph state graph. The graph loads claim, policy and history facts, screens/redacts claimant text, calculates fraud indicators, retrieves clause-level policy evidence, asks GPT-4o-mini to interpret narrative exclusions, applies deterministic precedence and settlement, validates outputs, interrupts for handler approval, then invokes the allowed MCP action. SQLite persists LangGraph checkpoints by thread. The MCP server exposes read and write tools and appends idempotent action records to `data/outbox`.

## Agentic characteristics
- Explicit state and node transitions in LangGraph.
- Conditional routing for fraud and approval.
- Dynamic policy retrieval and structured LLM assessment.
- Deterministic policy/risk/payout enforcement.
- Human interrupt/resume and persistent checkpointing.
- MCP tool contracts, bearer-token boundary and idempotent outbox.

## Security notes
The API demo includes local outbox adapter for easy evaluation. The MCP service separately exposes scoped read/write tokens and tools. For a hardened deployment, connect the API tool adapter to the MCP Streamable HTTP client and enforce per-tool scopes in MCP middleware; do not expose credentials to the browser. Customer JSON and ground truth are excluded from model context.
