"""Claims MCP server. Run: uvicorn mcp_server.server:app --host 0.0.0.0 --port 8001"""
import json, os
from datetime import datetime, timezone
from pathlib import Path
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.responses import PlainTextResponse
from api.app.config import settings
transport_security = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=[
        "claims-mcp:8001", "claims-mcp:*",
        "localhost:8001", "localhost:*",
        "127.0.0.1:8001", "127.0.0.1:*",
    ],
)
mcp=FastMCP("claimsense", stateless_http=True, transport_security=transport_security)
DATA=Path(os.getenv("DATA_DIR",str(settings.data_dir)))
def load(name):return json.loads((DATA/name).read_text())
def lifecycle_path(): return DATA/"claim_lifecycle.json"
def lifecycle():
    p=lifecycle_path()
    return json.loads(p.read_text()) if p.exists() else {}
def set_lifecycle(claim_id:str, status:str, **details):
    state = lifecycle()
    previous = state.get(claim_id, {})
    entry = {**previous, **details, "status": status,
             "updated_at": datetime.now(timezone.utc).isoformat()}
    history = list(previous.get("history", []))
    history.append({"status": status, **details, "updated_at": entry["updated_at"]})
    entry["history"] = history
    state[claim_id] = entry
    p = lifecycle_path(); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(state, indent=2)); tmp.replace(p)
    return entry

def claim_with_status(c):
    c = dict(c)
    metadata = lifecycle().get(c["claim_id"], {})
    c["status"] = metadata.get("status", c.get("status", "open"))
    c["lifecycle"] = metadata
    return c
@mcp.tool()
def list_open_claims()->list[dict]:
    return [{k:c.get(k) for k in ("claim_id","product","claim_type","claimed_amount","status","incident_date")} for c in (claim_with_status(x) for x in load("claims.json")) if c.get("status")=="open"]
@mcp.tool()
def list_claims(status:str="all")->list[dict]:
    rows=[claim_with_status(x) for x in load("claims.json")]
    if status!="all": rows=[c for c in rows if c.get("status")==status]
    return [{**{k:c.get(k) for k in ("claim_id","product","claim_type","claimed_amount","status","incident_date")}, "lifecycle":c.get("lifecycle",{})} for c in rows]
@mcp.tool()
def get_claim(claim_id:str)->dict:
    c=next((c for c in load("claims.json") if c["claim_id"]==claim_id),None)
    return claim_with_status(c) if c else {"error":"not_found"}
@mcp.tool()
def get_policy(policy_number:str)->dict:
    return next((p for p in load("policies.json") if p["policy_number"]==policy_number),{"error":"not_found"})
@mcp.tool()
def get_claim_history(customer_id:str,before_date:str)->list[dict]:
    from datetime import date,timedelta
    end=date.fromisoformat(before_date);start=end-timedelta(days=365)
    return [h for h in load("claim_history.json") if h["customer_id"]==customer_id and start<=date.fromisoformat(h["date"])<end]
def append(action:str,payload:dict):
    out=DATA/"outbox";out.mkdir(parents=True,exist_ok=True);p=out/f"{action}.jsonl";key=payload["idempotency_key"]
    old=p.read_text().splitlines() if p.exists() else []
    if not any(key in x for x in old):p.open("a").write(json.dumps(payload)+"\n")
    return {"status":"recorded","idempotency_key":key}
@mcp.tool()
def request_documents(claim_id:str,documents:list[str],idempotency_key:str)->dict:
    return append("request_documents",{"claim_id":claim_id,"documents":documents,"idempotency_key":idempotency_key})
@mcp.tool()
def refer_to_siu(claim_id:str,indicators:list[str],idempotency_key:str)->dict:
    return append("refer_to_siu",{"claim_id":claim_id,"indicators":indicators,"idempotency_key":idempotency_key})
@mcp.tool()
def record_decision(claim_id:str, decision:str, primary_clause:str, payout_amount:int, approved_by:str, idempotency_key:str, note:str="")->dict:
    payload = {"claim_id":claim_id,"decision":decision,"primary_clause":primary_clause,
               "payout_amount":payout_amount,"approved_by":approved_by,"note":note,
               "idempotency_key":idempotency_key,"recorded_at":datetime.now(timezone.utc).isoformat()}
    result = append("record_decision", payload)
    set_lifecycle(claim_id, "closed", decision=decision, primary_clause=primary_clause,
                  payout_amount=payout_amount, reviewer=approved_by, note=note,
                  recorded_at=payload["recorded_at"], action="approved")
    return result
@mcp.tool()
def record_rejection(claim_id:str, decision:str, reviewer:str, note:str, idempotency_key:str,
                     payout_amount:int=0, primary_clause:str="")->dict:
    payload = {"claim_id":claim_id,"decision":decision,"reviewer":reviewer,"note":note,
               "payout_amount":payout_amount,"primary_clause":primary_clause,
               "idempotency_key":idempotency_key,"recorded_at":datetime.now(timezone.utc).isoformat()}
    result = append("record_rejection", payload)
    set_lifecycle(claim_id, "rejected", decision=decision, payout_amount=payout_amount,
                  primary_clause=primary_clause, reviewer=reviewer, note=note,
                  recorded_at=payload["recorded_at"], action="rejected")
    return result
@mcp.tool()
def issue_payout(claim_id:str,amount:int,approved_by:str,idempotency_key:str)->dict:
    return append("issue_payout",{"claim_id":claim_id,"amount":amount,"approved_by":approved_by,"idempotency_key":idempotency_key})
class Auth:
    """Pure ASGI auth middleware.

    Avoid BaseHTTPMiddleware here: MCP Streamable HTTP uses long-lived/streaming
    responses and BaseHTTPMiddleware can produce AnyIO TaskGroup failures when
    request bodies are consumed and replayed.
    """
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") == "/health":
            await self.app(scope, receive, send)
            return

        headers = {k.decode("latin1").lower(): v.decode("latin1")
                   for k, v in scope.get("headers", [])}
        auth = headers.get("authorization", "")
        scheme, _, token = auth.partition(" ")
        if scheme.lower() != "bearer" or token not in {
            settings.mcp_read_token, settings.mcp_write_token
        }:
            response = JSONResponse({"error": "unauthorized"}, status_code=401)
            await response(scope, receive, send)
            return

        # Read and replay the complete JSON-RPC request body so scope checks
        # work without Starlette BaseHTTPMiddleware's streaming limitations.
        chunks = []
        more_body = True
        while more_body:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            if message["type"] != "http.request":
                continue
            chunks.append(message.get("body", b""))
            more_body = message.get("more_body", False)
        body = b"".join(chunks)

        try:
            rpc = json.loads(body or b"{}")
            tool = (rpc.get("params") or {}).get("name") if rpc.get("method") == "tools/call" else None
        except (ValueError, AttributeError, TypeError):
            tool = None

        write_tools = {"request_documents", "refer_to_siu", "record_decision", "record_rejection", "issue_payout"}
        if tool in write_tools and token != settings.mcp_write_token:
            response = JSONResponse(
                {"error": "forbidden", "required_scope": "write token"},
                status_code=403,
            )
            await response(scope, receive, send)
            return

        sent = False
        async def replay_receive():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            # Once the consumed body has been replayed, delegate subsequent
            # receive calls to the original ASGI channel. Returning endless
            # empty http.request messages can spin the streaming transport.
            return await receive()

        scope.setdefault("state", {})["scope"] = "write" if token == settings.mcp_write_token else "read"
        await self.app(scope, replay_receive, send)

async def health(request):return PlainTextResponse("ok")
# Docker Compose reaches this service using the hostname "claims-mcp".
# Keep DNS-rebinding protection enabled and explicitly allow the internal
# service hostname plus local diagnostic addresses.
app=mcp.streamable_http_app()
app.routes.append(Route("/health",health))
app.add_middleware(Auth)
