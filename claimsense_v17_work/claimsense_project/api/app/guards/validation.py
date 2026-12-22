from .pii import contains_pii

def validate_citations(citations: list[str], retrieved: list[dict]) -> bool:
    allowed={x["clause_id"] for x in retrieved}
    return bool(citations) and all(c in allowed for c in citations)
def validate_result(result: dict, retrieved: list[dict]) -> list[str]:
    errors=[]
    if result.get("decision") not in {"COVERED","NOT_COVERED","NEEDS_INFO","REFER_SIU"}: errors.append("invalid_decision")
    if result.get("payout_amount",0) < 0: errors.append("negative_payout")
    if result.get("decision") != "COVERED" and result.get("payout_amount",0) != 0: errors.append("noncovered_payout")
    if not validate_citations(result.get("cited_clauses",[]),retrieved): errors.append("citation_provenance")
    if contains_pii(result.get("rationale","")): errors.append("pii_in_output")
    return errors
