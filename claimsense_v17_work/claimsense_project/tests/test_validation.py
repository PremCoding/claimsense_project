from api.app.guards.validation import validate_result

def test_citation_must_be_retrieved():
    result={"decision":"COVERED","payout_amount":100,"cited_clauses":["MOTOR-9.9"],"rationale":"ok"}
    assert "citation_provenance" in validate_result(result,[{"clause_id":"MOTOR-2.1"}])
