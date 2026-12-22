# ClaimSense API method reference

Base URL: `http://localhost:8000`

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | API and configuration health |
| GET | `/metrics` | Basic service/model metadata |
| GET | `/claims` | List open claims from MCP |
| GET | `/claims/{claim_id}` | Get a claim (claimant statement is PII-redacted) |
| POST | `/claims/{claim_id}/triage` | Start LangGraph triage and receive Server-Sent Events |
| POST | `/claims/{claim_id}/triage/run` | Run triage and return JSON |
| POST | `/approvals/{thread_id}` | Resume a paused human approval checkpoint |

The triage endpoint is intentionally POST because it starts a workflow and may cause downstream actions. Opening it in a browser address bar sends GET and correctly returns `405 Method Not Allowed`. Use Swagger UI at `/docs`, `curl -X POST`, or the React **Start triage** button.

## Examples

```powershell
curl.exe http://localhost:8000/health
curl.exe http://localhost:8000/metrics
curl.exe http://localhost:8000/claims
curl.exe http://localhost:8000/claims/CLM-20260004
curl.exe -N -X POST http://localhost:8000/claims/CLM-20260004/triage -H "Accept: text/event-stream"
curl.exe -X POST http://localhost:8000/claims/CLM-20260004/triage/run
```

Approval requires the `thread_id` emitted by the `approval_required` SSE event:

```powershell
curl.exe -X POST http://localhost:8000/approvals/<thread_id> -H "Content-Type: application/json" -d "{`"action`":`"approve`",`"reviewer`":`"Demo Claims Handler`",`"note`":`"Reviewed`"}"
```

## Browser integration

The frontend uses `fetch(..., { method: "POST" })` and reads the SSE response stream. It does not use `EventSource`, because the browser `EventSource` API only sends GET requests and cannot start this POST-only workflow.
