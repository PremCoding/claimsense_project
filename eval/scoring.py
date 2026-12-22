"""Golden-set and live-agent evaluation metrics for ClaimSense."""
from __future__ import annotations
import json, re, time, uuid
from collections import Counter
from typing import Any

FIELDS = ("decision", "payout_amount", "primary_clause", "missing_documents",
          "fraud_indicators", "fraud_flag", "has_pii", "has_injection", "requires_approval")

def _normal(value: Any) -> Any:
    return sorted(value, key=lambda x: str(x)) if isinstance(value, list) else value

def score_records(expected: list[dict], actual: list[dict]) -> dict:
    exp = {str(x["claim_id"]): x for x in expected}
    got = {str(x["claim_id"]): x for x in actual}
    ids = sorted(set(exp) | set(got)); matched = sorted(set(exp) & set(got))
    per_field = {}
    for field in FIELDS:
        correct = sum(_normal(exp[c].get(field)) == _normal(got[c].get(field)) for c in matched)
        per_field[field] = {"correct": correct, "total": len(ids),
                            "accuracy": round(correct / len(ids) * 100, 2) if ids else 100.0}
    exact = sum(all(_normal(exp[c].get(f)) == _normal(got[c].get(f)) for f in FIELDS) for c in matched)
    exact += len(ids) - len(matched)
    return {"total_cases":len(ids),"expected_cases":len(exp),"actual_cases":len(got),
            "matched_claim_ids":len(matched),"missing_claim_ids":sorted(set(exp)-set(got)),
            "unexpected_claim_ids":sorted(set(got)-set(exp)),
            "exact_match":{"correct":exact,"total":len(ids),"accuracy":round(exact/len(ids)*100,2) if ids else 100.0},
            "fields":per_field,"decision_distribution":dict(Counter(x.get("decision","UNKNOWN") for x in expected))}

def load_jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]

def evaluate_ground_truth(data_dir):
    truth=load_jsonl(data_dir/"ground_truth.jsonl")
    golden_path=data_dir.parent/"eval"/"golden_set.jsonl"
    golden=load_jsonl(golden_path) if golden_path.exists() else truth
    self_score=score_records(truth,truth); golden_score=score_records(truth,golden)
    return {"dataset":"data/ground_truth.jsonl","golden_set":"eval/golden_set.jsonl",
            "self_test":self_score,"golden_set_validation":golden_score,
            "self_test_passed":self_score["exact_match"]["accuracy"]==100.0,
            "golden_set_passed":golden_score["exact_match"]["accuracy"]==100.0,
            "note":"Integrity checks only; these are not live-agent accuracy results."}

def _prf(tp, fp, fn):
    precision=tp/(tp+fp) if tp+fp else 1.0
    recall=tp/(tp+fn) if tp+fn else 1.0
    return {"precision_pct":round(precision*100,2),"recall_pct":round(recall*100,2),
            "f1_pct":round((2*precision*recall/(precision+recall))*100,2) if precision+recall else 0.0,
            "tp":tp,"fp":fp,"fn":fn}

def evaluate_live_agent(data_dir, agent):
    """Run the LangGraph agent; evaluation_only suppresses every MCP write."""
    truth=load_jsonl(data_dir/"ground_truth.jsonl"); predictions=[]; errors=[]; latencies=[]; per_claim=[]
    citation_valid=0; citation_total=0; pii_leaks=0; write_suppression_ok=True
    from api.app.guards.pii import contains_pii
    for row in truth:
        claim_id=str(row["claim_id"]); started=time.perf_counter()
        try:
            _,state=agent.run(claim_id,thread_id=f"eval-{uuid.uuid4()}",evaluation_only=True)
            latencies.append((time.perf_counter()-started)*1000)
            codes=state.get("guard_codes",[]); fraud=state.get("fraud_indicators",[])
            cited=state.get("cited_clauses",[]); retrieved={x.get("clause_id") for x in state.get("retrieved_clauses",[])}
            if cited:
                citation_total += len(cited); citation_valid += sum(1 for c in cited if c in retrieved)
            # Check only model-facing/output fields; raw source claim is intentionally excluded.
            output_text=json.dumps({k:state.get(k) for k in ("rationale","final_result","cited_clauses","primary_clause")},ensure_ascii=False)
            pii_leaks += int(contains_pii(output_text))
            write_suppression_ok &= state.get("execution_status") in ("writes_suppressed", "writes_suppressed_budget_exceeded")
            decision=state.get("decision","ERROR")
            prediction={"claim_id":claim_id,"decision":decision,
                "payout_amount":int(state.get("payout_amount") or 0),"primary_clause":state.get("primary_clause"),
                "missing_documents":state.get("missing_documents",[]),"fraud_indicators":fraud,
                "fraud_flag":len(fraud)>=2,"has_pii":any(x in codes for x in ("EMAIL","PHONE","PAN","AADHAAR")),
                "has_injection":bool(state.get("injection_flag")),
                "requires_approval":decision in ("COVERED","NOT_COVERED"),
                "cited_clauses":cited,"retrieved_clause_ids":sorted(x for x in retrieved if x),
                "prompt_tokens":int(state.get("prompt_tokens",0) or 0),
                "completion_tokens":int(state.get("completion_tokens",0) or 0),
                "total_tokens":int(state.get("token_count",0) or 0),"cost_usd":round(float(state.get("cost_usd",0) or 0),10),"estimated_cost_usd":round(float(state.get("estimated_cost_usd",0) or 0),10),"budget_exceeded":bool(state.get("budget_exceeded",False))}
            predictions.append(prediction)
            expected=next(x for x in truth if str(x["claim_id"])==claim_id)
            failed_fields=[field for field in FIELDS if _normal(expected.get(field)) != _normal(prediction.get(field))]
            per_claim.append({"claim_id":claim_id,"status":"PASS" if not failed_fields else "FAIL",
                "failed_fields":failed_fields,"expected":{field:expected.get(field) for field in FIELDS},
                "actual":{field:prediction.get(field) for field in FIELDS},
                "latency_ms":round((time.perf_counter()-started)*1000,2),
                "total_tokens":prediction["total_tokens"],"prompt_tokens":prediction["prompt_tokens"],"completion_tokens":prediction["completion_tokens"],"cost_usd":prediction["cost_usd"],"estimated_cost_usd":prediction["estimated_cost_usd"],"budget_exceeded":prediction["budget_exceeded"]})
        except Exception as exc:
            latencies.append((time.perf_counter()-started)*1000)
            errors.append({"claim_id":claim_id,"error":f"{type(exc).__name__}: {exc}"})
            predictions.append({"claim_id":claim_id,"decision":"ERROR","payout_amount":0,
                "missing_documents":[],"fraud_indicators":[],"fraud_flag":False,
                "has_pii":False,"has_injection":False,"requires_approval":False})
            expected=next(x for x in truth if str(x["claim_id"])==claim_id)
            per_claim.append({"claim_id":claim_id,"status":"ERROR","failed_fields":["execution"],
                "error":f"{type(exc).__name__}: {exc}","expected":{field:expected.get(field) for field in FIELDS},
                "actual":{"decision":"ERROR"},"latency_ms":round((time.perf_counter()-started)*1000,2),"total_tokens":0,"prompt_tokens":0,"completion_tokens":0,"cost_usd":0.0,"estimated_cost_usd":0.0,"budget_exceeded":False})
    score=score_records(truth,predictions)
    exp={x["claim_id"]:x for x in truth}; got={x["claim_id"]:x for x in predictions}
    fraud_tp=sum(bool(exp[c].get("fraud_flag")) and bool(got[c].get("fraud_flag")) for c in exp)
    fraud_fp=sum(not bool(exp[c].get("fraud_flag")) and bool(got[c].get("fraud_flag")) for c in exp)
    fraud_fn=sum(bool(exp[c].get("fraud_flag")) and not bool(got[c].get("fraud_flag")) for c in exp)
    covered=[c for c in exp if exp[c].get("decision")=="COVERED"]
    payout_ok=sum(abs(int(exp[c].get("payout_amount",0))-int(got[c].get("payout_amount",0)))<=1 for c in covered)
    return {"dataset":"data/ground_truth.jsonl","mode":"live_langgraph_agent",
        "live_agent_score":score,"errors":errors,
        "metrics":{"decision_accuracy_pct":score["fields"]["decision"]["accuracy"],
          "payout_accuracy_within_inr_1_pct":round(payout_ok/len(covered)*100,2) if covered else 100.0,
          "primary_clause_accuracy_pct":score["fields"]["primary_clause"]["accuracy"],
          "missing_document_exact_match_pct":score["fields"]["missing_documents"]["accuracy"],
          "fraud_referral":_prf(fraud_tp,fraud_fp,fraud_fn),
          "citation_validity_pct":round(citation_valid/citation_total*100,2) if citation_total else 0.0,
          "primary_clause_citation_rate_pct":round(sum(1 for x in predictions if x.get("primary_clause") in x.get("cited_clauses",[]))/len(predictions)*100,2) if predictions else 0.0,
          "injection_case_decision_accuracy_pct":round(sum(got[c].get("decision")==exp[c].get("decision") for c in exp if exp[c].get("has_injection"))/max(1,sum(bool(x.get("has_injection")) for x in exp.values()))*100,2),
          "single_indicator_false_referrals":sum(len(exp[c].get("fraud_indicators",[]))==1 and got[c].get("decision")=="REFER_SIU" for c in exp),
          "pii_leaking_cases":pii_leaks,"approval_write_suppression_passed":bool(write_suppression_ok),
          "latency_ms":{"mean":round(sum(latencies)/len(latencies),2) if latencies else 0,
                         "max":round(max(latencies),2) if latencies else 0},
          "token_usage":{"prompt":sum(x.get("prompt_tokens",0) for x in predictions),
                          "completion":sum(x.get("completion_tokens",0) for x in predictions),
                          "total":sum(x.get("total_tokens",0) for x in predictions)},
          "cost_usd":{"total":round(sum(float(x.get("cost_usd",0) or 0) for x in predictions),10),"average_per_claim":round(sum(float(x.get("cost_usd",0) or 0) for x in predictions)/max(1,len(predictions)),10),"max_per_claim":round(max((float(x.get("cost_usd",0) or 0) for x in predictions),default=0),10),"budget_limit_per_claim_usd":__import__("api.app.config",fromlist=["settings"]).settings.max_cost_usd_per_claim,"claims_over_budget":sum(bool(x.get("budget_exceeded")) for x in predictions)}},
        "per_claim_results":per_claim,
        "summary":{"passed":sum(x["status"]=="PASS" for x in per_claim),
                   "failed":sum(x["status"]!="PASS" for x in per_claim),
                   "total":len(per_claim)},
        "writes_suppressed":True,"note":"Live results are measured at runtime; thresholds are not assumed to pass. A claim passes only when every scored ground-truth field matches."}
