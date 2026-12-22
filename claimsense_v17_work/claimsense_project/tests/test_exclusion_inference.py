import json
from pathlib import Path

from api.app.services.rules import apply_rules, infer_exclusion_from_claim


def test_explicit_policy_exclusions_match_ground_truth():
    data = Path(__file__).parents[1] / "data"
    claims = json.loads((data / "claims.json").read_text())
    policies = {p["policy_number"]: p for p in json.loads((data / "policies.json").read_text())}
    history = json.loads((data / "claim_history.json").read_text())
    truth = {x["claim_id"]: x for x in map(json.loads, (data / "ground_truth.jsonl").read_text().splitlines())}

    mismatches = []
    for claim in claims:
        expected = truth[claim["claim_id"]]
        policy = policies[claim["policy_number"]]
        exclusion = infer_exclusion_from_claim(claim, policy)
        decision, clause, missing, amount, _, fraud = apply_rules(claim, policy, history, exclusion)
        if (decision != expected["decision"] or clause != expected["primary_clause"]
            or sorted(missing) != sorted(expected["missing_documents"])
            or (expected["decision"] == "COVERED" and abs(amount - expected["payout_amount"]) > 1)
            or sorted(fraud) != sorted(expected["fraud_indicators"])):
            mismatches.append(claim["claim_id"])
    assert not mismatches, f"Ground-truth mismatches: {mismatches}"


def test_generic_hospital_treatment_is_not_preexisting_condition():
    claim = {"product": "TRAVEL", "claim_type": "medical_abroad", "claimant_statement": "I was taken to hospital and treated for two days."}
    policy = {"inception_date": "2026-01-01"}
    assert infer_exclusion_from_claim(claim, policy) is None
