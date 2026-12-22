from typing import Literal
from pydantic import BaseModel, Field
Decision = Literal["COVERED", "NOT_COVERED", "NEEDS_INFO", "REFER_SIU"]
class ClauseHit(BaseModel):
    clause_id: str; title: str; text: str; score: float
class TriageResult(BaseModel):
    claim_id: str; decision: Decision; payout_amount: int = 0; primary_clause: str
    cited_clauses: list[str] = Field(default_factory=list); missing_documents: list[str] = Field(default_factory=list)
    fraud_indicators: list[str] = Field(default_factory=list); rationale: str
    payout_breakdown: dict = Field(default_factory=dict); status: str = "recommended"
    stop_reason: str | None = None; thread_id: str | None = None; tokens: int = 0; cost_usd: float = 0
    latency_ms: int = 0
class ApprovalIn(BaseModel):
    action: Literal["approve", "edit", "reject"]
    reviewer: str = Field(min_length=1, max_length=100)
    note: str = ""
    payout_override: int | None = Field(default=None, ge=0)
