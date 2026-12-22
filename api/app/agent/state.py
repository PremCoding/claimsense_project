from typing import TypedDict, Any
class AgentState(TypedDict, total=False):
    thread_id: str; claim_id: str; claim: dict; policy: dict; claim_history: list
    redacted_statement: str; guard_codes: list[str]; injection_flag: bool; fraud_indicators: list[str]
    retrieved_clauses: list[dict]; candidate_assessment: dict; decision: str; primary_clause: str
    cited_clauses: list[str]; missing_documents: list[str]; payout_amount: int; payout_breakdown: dict
    rationale: str; approval_payload: dict; approval_input: dict; status: str; stop_reason: str
    token_count: int; cost_usd: float; exclusion_clause: str|None; final_result: dict
