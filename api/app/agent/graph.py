from pathlib import Path
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import interrupt, Command
from api.app.agent.state import AgentState
from api.app.agent.nodes.core import screen_input, fraud_check, assess_coverage, decide
from api.app.retrieval.search import PolicyRetriever
from api.app.config import settings
from api.app.guards.validation import validate_result
import sqlite3, json, uuid

class ClaimSenseAgent:
    def __init__(self, data_dir=None):
        self.data_dir=Path(data_dir or settings.data_dir)
        self.retriever=PolicyRetriever(self.data_dir)
        self.llm=None
        if settings.openai_api_key:
            from langchain_openai import ChatOpenAI
            kw={"model":settings.llm_model,"api_key":settings.openai_api_key,"temperature":0,"max_tokens":settings.llm_max_completion_tokens}
            if settings.llm_base_url:kw["base_url"]=settings.llm_base_url
            self.llm=ChatOpenAI(**kw)
        self.conn=sqlite3.connect(settings.checkpoint_db,check_same_thread=False)
        self.checkpointer=SqliteSaver(self.conn); self.checkpointer.setup()
        g=StateGraph(AgentState)
        g.add_node("load_claim",self.load_claim); g.add_node("screen_input",screen_input)
        g.add_node("fraud_check",fraud_check); g.add_node("retrieve_clauses",self.retrieve); g.add_node("retrieve_siu_evidence",self.retrieve_siu)
        g.add_node("assess_coverage",self.assess); g.add_node("apply_business_rules",decide); g.add_node("validate_assessment",self.validate)
        g.add_node("approval_gate",self.approval_gate); g.add_node("execute_mcp_action",self.execute)
        g.add_node("generate_final_response",self.finalize); g.add_node("halt",lambda s:{"status":"halted"})
        g.add_edge(START,"load_claim");g.add_edge("load_claim","screen_input");g.add_edge("screen_input","fraud_check")
        g.add_conditional_edges("fraud_check",lambda s:"siu" if len(s.get("fraud_indicators",[]))>=2 else "normal",{"siu":"retrieve_siu_evidence","normal":"retrieve_clauses"})
        g.add_edge("retrieve_siu_evidence","apply_business_rules");g.add_edge("retrieve_clauses","assess_coverage");g.add_edge("assess_coverage","apply_business_rules");g.add_edge("apply_business_rules","validate_assessment")
        g.add_conditional_edges("validate_assessment",lambda s:"approval" if s["decision"] in ("COVERED","NOT_COVERED") else "act",{"approval":"approval_gate","act":"execute_mcp_action"})
        g.add_edge("approval_gate","execute_mcp_action");g.add_edge("execute_mcp_action","generate_final_response");g.add_edge("generate_final_response",END)
        self.graph=g.compile(checkpointer=self.checkpointer)
    def load_claim(self,s):
        from api.app.services.mcp_client import call_mcp_tool
        claim=call_mcp_tool("get_claim",{"claim_id":s["claim_id"]})
        if not isinstance(claim,dict) or claim.get("error")=="not_found":raise ValueError("Claim not found")
        policy=call_mcp_tool("get_policy",{"policy_number":claim["policy_number"]})
        history=call_mcp_tool("get_claim_history",{"customer_id":claim["customer_id"],"before_date":claim["incident_date"]})
        return {"claim":claim,"policy":policy,"claim_history":history}
    def retrieve(self,s):
        q=s["claim"]["claim_type"]+" "+s.get("redacted_statement","")
        hits=self.retriever.search_clauses(q,s["claim"]["product"],k=20)
        # Explicitly retrieve the applicable cover and settlement clauses so citation provenance is verifiable.
        from api.app.services.rules import COVER
        product=s["claim"]["product"]; kind=s["claim"]["claim_type"]
        required=[COVER[(product,kind)],"GEN-1.1","GEN-2.1","GEN-3.1"]
        required += (["MOTOR-5.1","MOTOR-5.2","MOTOR-5.3"] if product=="MOTOR" else ["HOME-5.1","HOME-5.2","HOME-5.3"] if product=="HOME" else ["TRAVEL-5.1","TRAVEL-5.2"])
        by_id={h["clause_id"]:h for h in hits}
        for clause in self.retriever.clauses:
            if clause.clause_id in required and clause.clause_id not in by_id:
                by_id[clause.clause_id]={"clause_id":clause.clause_id,"title":clause.title,"text":clause.text,"score":0.0}
        return {"retrieved_clauses":list(by_id.values())}
    def retrieve_siu(self,s):
        clause=next(c for c in self.retriever.clauses if c.clause_id=="GEN-3.1")
        return {"retrieved_clauses":[{"clause_id":clause.clause_id,"title":clause.title,"text":clause.text,"score":1.0}]}
    def assess(self,s):
        return assess_coverage(s,self.llm,
            max_cost_usd=settings.max_cost_usd_per_claim,
            input_rate=settings.llm_input_cost_per_1m,
            output_rate=settings.llm_output_cost_per_1m,
            max_completion_tokens=settings.llm_max_completion_tokens)
    def validate(self,s):
        from api.app.guards.validation import validate_result
        candidate={"decision":s.get("decision"),"payout_amount":s.get("payout_amount",0),"cited_clauses":s.get("cited_clauses",[]),"rationale":s.get("rationale","")}
        errors=validate_result(candidate,s.get("retrieved_clauses",[]))
        if s.get("budget_exceeded"):
            return {"status":"halted","stop_reason":"cost_budget_exceeded","decision":"NEEDS_INFO",
                    "payout_amount":0,"primary_clause":"GEN-2.1","cited_clauses":["GEN-2.1"],
                    "missing_documents":[],"rationale":s.get("budget_reason") or "Per-claim cost budget exceeded; no write was performed."}
        if errors:
            # Safe failure: never execute a write on invalid model/agent output.
            return {"status":"halted","stop_reason":"output_validation:"+",".join(errors),"decision":"NEEDS_INFO","payout_amount":0,"primary_clause":"GEN-2.1","cited_clauses":["GEN-2.1"],"missing_documents":[],"rationale":"Assessment halted because output validation failed."}
        return {"status":"validated"}
    def approval_gate(self,s):
        # Evaluation runs must traverse the complete graph without pausing for
        # a human interrupt. execute() independently suppresses all MCP writes.
        if s.get("evaluation_only"):
            return {"approval_input":{"action":"approved","reviewer":"evaluation-harness"},"status":"evaluation_approved_no_write"}
        answer=interrupt({"action":"record_decision" if s["decision"]=="NOT_COVERED" else "record_decision_and_payout","decision":s["decision"],"payout_amount":s["payout_amount"],"primary_clause":s["primary_clause"]})
        if answer.get("action")=="reject":return {"approval_input":answer,"status":"rejected"}
        if answer.get("action")=="edit":
            if not answer.get("note") or answer.get("payout_override") is None:raise ValueError("Edited payout requires amount and note")
            return {"approval_input":answer,"payout_amount":int(answer["payout_override"]),"status":"approved_edited"}
        return {"approval_input":answer,"status":"approved"}
    def execute(self,s):
        if s.get("budget_exceeded"):
            return {"status":"halted","execution_status":"writes_suppressed_budget_exceeded"}
        if s.get("evaluation_only"):
            return {"status":"evaluation_only","execution_status":"writes_suppressed"}
        approval=s.get("approval_input")
        if s["decision"] in ("COVERED","NOT_COVERED") and approval and approval.get("action")=="reject":
            from api.app.services.mcp_client import call_mcp_tool
            result=call_mcp_tool("record_rejection", {"claim_id":s["claim_id"],"decision":s["decision"],"reviewer":approval.get("reviewer",""),"note":approval.get("note",""),"payout_amount":s.get("payout_amount",0),"primary_clause":s.get("primary_clause",""),"idempotency_key":f"{s['claim_id']}:rejected"}, True)
            return {"status":"rejected","execution_status":"rejection_recorded","mcp_result":result}
        if s["decision"] in ("COVERED","NOT_COVERED") and not approval:
            return {"status":"halted","execution_status":"no_write"}
        from api.app.services.mcp_client import execute_action
        return execute_action(s)
    def finalize(self,s):
        r={k:s.get(k) for k in ["claim_id","decision","payout_amount","primary_clause","cited_clauses","missing_documents","fraud_indicators","rationale","payout_breakdown","status","stop_reason"]}
        r["telemetry"]={"prompt_tokens":int(s.get("prompt_tokens",0) or 0),"completion_tokens":int(s.get("completion_tokens",0) or 0),"total_tokens":int(s.get("token_count",0) or 0),
            "cost_usd":round(float(s.get("cost_usd",0) or 0),10),"estimated_cost_usd":round(float(s.get("estimated_cost_usd",0) or 0),10),
            "max_cost_usd_per_claim":settings.max_cost_usd_per_claim,"budget_exceeded":bool(s.get("budget_exceeded",False)),
            "budget_status":"EXCEEDED" if s.get("budget_exceeded") else "WITHIN_BUDGET",
            "input_cost_per_1m":settings.llm_input_cost_per_1m,"output_cost_per_1m":settings.llm_output_cost_per_1m,"retrieval_model":("Hybrid BM25 + Sentence Transformers (BAAI/bge-small-en-v1.5; RRF)" if self.retriever.embedding_status == "ready" else "BM25 fallback; embedding model unavailable"),"embedding_model":"BAAI/bge-small-en-v1.5","retrieval_method":"Reciprocal Rank Fusion (RRF)"}
        r["thread_id"]=s.get("thread_id");return {"final_result":r}
    def run(self,claim_id,thread_id=None,evaluation_only=False):
        tid=thread_id or str(uuid.uuid4()); config={"configurable":{"thread_id":tid},"recursion_limit":settings.max_steps+5}
        out=self.graph.invoke({"claim_id":claim_id,"thread_id":tid,"evaluation_only":evaluation_only},config)
        return tid,out
    def resume(self,thread_id,approval):
        config={"configurable":{"thread_id":thread_id},"recursion_limit":settings.max_steps+5}
        return self.graph.invoke(Command(resume=approval),config)
