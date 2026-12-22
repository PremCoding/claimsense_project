"""Official MCP Python SDK client for the claims Streamable HTTP server."""
import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from api.app.config import settings


def _normalise_result(result):
    """Unwrap MCP SDK structured results into the actual tool return value."""
    structured = getattr(result, "structuredContent", None)
    if structured is not None:
        # FastMCP may wrap a tool's return value in a single `result` field.
        if isinstance(structured, dict) and set(structured) == {"result"}:
            return structured["result"]
        return structured

    content = getattr(result, "content", []) or []
    for item in content:
        value = getattr(item, "text", None)
        if value:
            try:
                parsed = json.loads(value)
                if isinstance(parsed, dict) and set(parsed) == {"result"}:
                    return parsed["result"]
                return parsed
            except json.JSONDecodeError:
                return value
    return {}


async def _call_tool(name: str, arguments: dict, write: bool = False):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    token = settings.mcp_write_token if write else settings.mcp_read_token
    headers = {"Authorization": f"Bearer {token}"}
    async with streamablehttp_client(settings.mcp_url, headers=headers) as (read_stream, write_stream, _):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            result = await session.call_tool(name, arguments)
            if getattr(result, "isError", False):
                detail = _normalise_result(result)
                raise RuntimeError(f"MCP tool {name} failed: {detail}")
            return _normalise_result(result)


def call_mcp_tool(name: str, arguments: dict, write: bool = False):
    """Sync bridge for synchronous LangGraph nodes, safe under an ASGI event loop."""
    coro = _call_tool(name, arguments, write)
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def execute_action(state):
    decision = state["decision"]
    claim_id = state["claim_id"]
    approval = state.get("approval_input") or {}
    reviewer = approval.get("reviewer", "system")
    if decision == "NEEDS_INFO":
        result = call_mcp_tool("request_documents", {
            "claim_id": claim_id,
            "documents": state.get("missing_documents", []),
            "idempotency_key": f"{claim_id}:request_documents",
        }, True)
        return {"execution_status": "written_to_mcp_outbox", "action": "request_documents", "mcp_result": result}
    if decision == "REFER_SIU":
        result = call_mcp_tool("refer_to_siu", {
            "claim_id": claim_id,
            "indicators": state.get("fraud_indicators", []),
            "idempotency_key": f"{claim_id}:refer_to_siu",
        }, True)
        return {"execution_status": "written_to_mcp_outbox", "action": "refer_to_siu", "mcp_result": result}
    result = call_mcp_tool("record_decision", {
        "claim_id": claim_id,
        "decision": decision,
        "primary_clause": state["primary_clause"],
        "payout_amount": state.get("payout_amount", 0),
        "approved_by": reviewer,
        "note": approval.get("note", ""),
        "idempotency_key": f"{claim_id}:record_decision",
    }, True)
    if decision == "COVERED":
        payout = call_mcp_tool("issue_payout", {
            "claim_id": claim_id,
            "amount": state.get("payout_amount", 0),
            "approved_by": reviewer,
            "idempotency_key": f"{claim_id}:issue_payout",
        }, True)
        return {"execution_status": "written_to_mcp_outbox", "action": "record_decision+issue_payout", "mcp_result": {"decision": result, "payout": payout}}
    return {"execution_status": "written_to_mcp_outbox", "action": "record_decision", "mcp_result": result}
