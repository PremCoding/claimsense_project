from api.app.services.rules import apply_rules,payout,fraud_indicators

def test_fraud_threshold_single_indicator():
    claim={"incident_date":"2025-01-10","reported_date":"2025-01-15","customer_id":"c"}
    policy={"inception_date":"2025-01-01","expiry_date":"2026-01-01"}
    assert fraud_indicators(claim,policy,[])==["a"]

def test_baggage_under_12_not_covered():
    c={"product":"TRAVEL","claim_type":"baggage_delay","incident_date":"2025-02-01","reported_date":"2025-02-02","customer_id":"x","trip":{"baggage_delay_hours":8},"documents_received":["airline_pir"]}
    p={"inception_date":"2025-01-01","expiry_date":"2025-12-31"}
    assert apply_rules(c,p,[])[0:2]==("NOT_COVERED","TRAVEL-2.2")

def test_motor_depreciation_and_deductible():
    c={"product":"MOTOR","claim_type":"collision","vehicle":{"age_years":4},"estimate":{"parts":100000,"labour":10000}}
    p={"sum_insured":200000}
    amount,detail=payout(c,p)
    assert amount==77500 and detail["depreciation_rate"]==.3
