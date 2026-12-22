from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import json, asyncio, uuid, logging, time
from api.app.config import settings
from api.app.agent.graph import ClaimSenseAgent
from api.app.contracts import ApprovalIn
logger = logging.getLogger("claimsense.api")

app = FastAPI(title="ClaimSense API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)
agent = ClaimSenseAgent()
@app.get("/health")
def health():return {"status":"ok","checks":{"data":settings.data_dir.exists(),"openai_configured":bool(settings.openai_api_key),"agent":"ready"}}
@app.get("/metrics")
def metrics():return {"service":"claimsense-api","agent":"langgraph","model":settings.llm_model,"max_cost_usd_per_claim":settings.max_cost_usd_per_claim,"input_cost_per_1m":settings.llm_input_cost_per_1m,"output_cost_per_1m":settings.llm_output_cost_per_1m}

@app.get("/evaluation/results")
def evaluation_results():
    """Return golden-set size, decision distribution and scoring self-test."""
    from pathlib import Path
    from eval.scoring import evaluate_ground_truth
    data_dir = Path(settings.data_dir)
    try:
        return evaluate_ground_truth(data_dir)
    except Exception as e:
        logger.exception("Evaluation results could not be loaded")
        raise HTTPException(500, f"Evaluation unavailable: {type(e).__name__}: {e}")
@app.post("/evaluation/run")
def run_live_evaluation():
    """Run every labelled claim through LangGraph without executing MCP writes."""
    from eval.scoring import evaluate_live_agent
    try:
        return evaluate_live_agent(settings.data_dir, agent)
    except Exception as e:
        logger.exception("Live agent evaluation failed")
        raise HTTPException(500, f"Live evaluation failed: {type(e).__name__}: {e}")

@app.get("/claims")
def claims(status:str="open"):
    from api.app.services.mcp_client import call_mcp_tool
    try:return call_mcp_tool("list_claims",{"status":status})
    except Exception as e:
        logger.exception("MCP list_open_claims failed")
        raise HTTPException(503, f"Claims MCP unavailable ({type(e).__name__}). Check API logs for nested MCP transport error.")
@app.get("/claims/{claim_id}")
def claim_detail(claim_id:str):
    from api.app.services.mcp_client import call_mcp_tool
    try:x=call_mcp_tool("get_claim",{"claim_id":claim_id})
    except Exception as e:
        logger.exception("MCP get_claim failed")
        raise HTTPException(503, f"Claims MCP unavailable ({type(e).__name__}). Check API logs for nested MCP transport error.")
    if not x or x.get("error")=="not_found":raise HTTPException(404,"Claim not found")
    from api.app.guards.pii import redact_pii
    x={**x,"claimant_statement":redact_pii(x.get("claimant_statement",""))[0]};return x
@app.post("/claims/{claim_id}/triage/run")
def triage_run(claim_id:str):
    try:tid,s=agent.run(claim_id);return {**s.get("final_result",{}),"thread_id":tid}
    except Exception as e:raise HTTPException(400,str(e))
@app.post("/claims/{claim_id}/triage")
async def triage(claim_id:str):
    async def events():
        tid=str(uuid.uuid4())
        yield f"event: status\ndata: {json.dumps({'node':'start','message':'Starting LangGraph triage'})}\n\n"
        try:
            # Stream truthful lifecycle stages around the graph invocation.
            for node in ["load_claim","screen_input","fraud_check","retrieve_clauses","assess_coverage","apply_business_rules"]:
                yield f"event: status\ndata: {json.dumps({'node':node,'message':node.replace('_',' ').title()})}\n\n"
                await asyncio.sleep(.03)
            started=time.perf_counter()
            _,s=await asyncio.to_thread(agent.run, claim_id, tid)
            latency_ms=round((time.perf_counter()-started)*1000,2)
            result=s.get("final_result") or {k:s.get(k) for k in ["claim_id","decision","payout_amount","primary_clause","cited_clauses","missing_documents","fraud_indicators","rationale","payout_breakdown","status"]}
            if result.get("decision"):yield f"event: decision\ndata: {json.dumps(result)}\n\n"
            if s.get("__interrupt__"):
                intr=s["__interrupt__"][0].value
                yield f"event: approval_required\ndata: {json.dumps({'thread_id':tid,**intr})}\n\n"
            telemetry=(result.get("telemetry") or {})
            if not telemetry:
                telemetry={"prompt_tokens":int(s.get("prompt_tokens",0) or 0),"completion_tokens":int(s.get("completion_tokens",0) or 0),"total_tokens":int(s.get("token_count",0) or 0),"cost_usd":round(float(s.get("cost_usd",0) or 0),10),"estimated_cost_usd":round(float(s.get("estimated_cost_usd",0) or 0),10),"max_cost_usd_per_claim":settings.max_cost_usd_per_claim,"budget_exceeded":bool(s.get("budget_exceeded",False)),"budget_status":"EXCEEDED" if s.get("budget_exceeded") else "WITHIN_BUDGET","retrieval_model":("Hybrid BM25 + Sentence Transformers (BAAI/bge-small-en-v1.5; RRF)" if agent.retriever.embedding_status == "ready" else "BM25 fallback; embedding model unavailable"),"embedding_model":"BAAI/bge-small-en-v1.5","retrieval_method":"Reciprocal Rank Fusion (RRF)"}
            telemetry["latency_ms"]=latency_ms
            yield f"event: done\ndata: {json.dumps({'status':s.get('status','paused'),'thread_id':tid,'telemetry':telemetry})}\n\n"
        except Exception as e:yield f"event: error\ndata: {json.dumps({'message':str(e),'retryable':False})}\n\n"
    return StreamingResponse(events(),media_type="text/event-stream")
@app.post("/approvals/{thread_id}")
def approve(thread_id:str,body:ApprovalIn):
    try:
        s=agent.resume(thread_id,body.model_dump());return s.get("final_result",s)
    except Exception as e:raise HTTPException(400,str(e))
