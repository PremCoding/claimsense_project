# Requirement traceability (baseline)
| Requirement | Implementation | Evidence |
|---|---|---|
| LangGraph state graph | `api/app/agent/graph.py` | agent tests |
| GPT-4o-mini structured narrative assessment | `api/app/agent/nodes/core.py` | configured via env; mock-safe fallback |
| Policy retrieval and citations | `api/app/retrieval/` | retrieval tests |
| Fraud and precedence | `api/app/services/rules.py` | rule tests |
| PII and injection guards | `api/app/guards/` | guard tests |
| Approval interrupt/resume | `graph.py`, `/approvals/{thread_id}` | manual integration verification required |
| MCP read/write tools | `mcp_server/server.py` | MCP auth/tool tests |
| SSE UI | `api/app/main.py`, `web/src/App.tsx` | browser smoke test |
| Evaluation | `eval/harness.py` | run harness for actual metrics |
