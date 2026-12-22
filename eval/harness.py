"""Evaluation harness compares deterministic agent outcomes against evaluation-only truth."""
import json, argparse
from pathlib import Path
from api.app.services.rules import apply_rules

def evaluate(data_dir:Path):
    claims=json.loads((data_dir/"claims.json").read_text());policies={p["policy_number"]:p for p in json.loads((data_dir/"policies.json").read_text())};history=json.loads((data_dir/"claim_history.json").read_text())
    truth={x["claim_id"]:x for x in (json.loads(line) for line in (data_dir/"ground_truth.jsonl").read_text().splitlines())}
    correct=0; payout_ok=0; covered=0; total=len(claims)
    for c in claims:
        # Exclusion inference is LLM-dependent; this baseline rule-only harness measures structured deterministic paths.
        d,cl,miss,amt,br,fr=apply_rules(c,policies[c["policy_number"]],history,None)
        t=truth[c["claim_id"]];correct+=d==t["decision"]
        if t["decision"]=="COVERED":covered+=1;payout_ok+=abs(amt-t["payout_amount"])<=1
    return {"claims":total,"decision_accuracy":round(correct/total,4) if total else 0,"covered_cases":covered,"payout_within_inr_1":round(payout_ok/covered,4) if covered else 0,"note":"Rule-only baseline; exclusions require LLM narrative assessment. These are measured results when run, not pre-claimed targets."}
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--data",default="data");a=ap.parse_args();print(json.dumps(evaluate(Path(a.data)),indent=2))
