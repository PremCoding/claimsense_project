from eval.scoring import score_records


def test_ground_truth_scored_against_itself_is_100_percent():
    rows = [
        {"claim_id": "CLM-1", "decision": "COVERED", "payout_amount": 1200,
         "primary_clause": "MOTOR-2.1", "missing_documents": [], "fraud_indicators": [],
         "fraud_flag": False, "has_pii": False, "has_injection": False,
         "requires_approval": True},
        {"claim_id": "CLM-2", "decision": "REFER_SIU", "payout_amount": 0,
         "primary_clause": "GEN-3.1", "missing_documents": [], "fraud_indicators": ["a", "b"],
         "fraud_flag": True, "has_pii": False, "has_injection": True,
         "requires_approval": False},
    ]
    result = score_records(rows, rows)
    assert result["exact_match"]["accuracy"] == 100.0
    assert all(item["accuracy"] == 100.0 for item in result["fields"].values())


def test_missing_or_changed_prediction_does_not_score_100():
    expected = [{"claim_id": "CLM-1", "decision": "COVERED", "payout_amount": 100}]
    actual = [{"claim_id": "CLM-1", "decision": "NOT_COVERED", "payout_amount": 0}]
    assert score_records(expected, actual)["exact_match"]["accuracy"] == 0.0


def test_evaluation_integrity_checks_are_distinct_from_live_accuracy(tmp_path):
    import json
    from eval.scoring import evaluate_ground_truth
    data=tmp_path/"data"; data.mkdir(); ev=tmp_path/"eval"; ev.mkdir()
    row={"claim_id":"CLM-1","decision":"COVERED","payout_amount":100,
         "primary_clause":"MOTOR-2.1","missing_documents":[],"fraud_indicators":[],
         "fraud_flag":False,"has_pii":False,"has_injection":False,"requires_approval":True}
    (data/"ground_truth.jsonl").write_text(json.dumps(row)+"\n")
    (ev/"golden_set.jsonl").write_text(json.dumps(row)+"\n")
    result=evaluate_ground_truth(data)
    assert result["self_test_passed"] is True
    assert result["golden_set_passed"] is True
    assert "not live-agent accuracy" in result["note"]
