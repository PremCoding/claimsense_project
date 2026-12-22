"""ClaimSense evaluation CLI: deterministic baseline, integrity, or live agent."""
import argparse
import json
from pathlib import Path
from api.app.services.rules import apply_rules
from eval.scoring import evaluate_ground_truth, evaluate_live_agent, load_jsonl


def evaluate_baseline(data_dir: Path):
    claims=json.loads((data_dir/"claims.json").read_text(encoding="utf-8"))
    policies={p["policy_number"]:p for p in json.loads((data_dir/"policies.json").read_text(encoding="utf-8"))}
    history=json.loads((data_dir/"claim_history.json").read_text(encoding="utf-8"))
    truth={x["claim_id"]:x for x in load_jsonl(data_dir/"ground_truth.jsonl")}
    correct=payout_ok=covered=0
    for claim in claims:
        decision,clause,missing,amount,_,fraud=apply_rules(claim,policies[claim["policy_number"]],history,None)
        expected=truth[claim["claim_id"]]
        correct += decision==expected["decision"]
        if expected["decision"]=="COVERED":
            covered += 1; payout_ok += abs(amount-expected["payout_amount"])<=1
    return {"mode":"deterministic_rule_baseline","claims":len(claims),
            "decision_accuracy_pct":round(correct/len(claims)*100,2) if claims else 0,
            "covered_cases":covered,
            "payout_accuracy_within_inr_1_pct":round(payout_ok/covered*100,2) if covered else 0,
            "note":"Baseline excludes narrative-only LLM interpretation and is not live-agent performance."}

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--data",default="data")
    parser.add_argument("--mode",choices=("baseline","integrity","live"),default="baseline")
    args=parser.parse_args(); data_dir=Path(args.data)
    if args.mode=="baseline": result=evaluate_baseline(data_dir)
    elif args.mode=="integrity": result=evaluate_ground_truth(data_dir)
    else:
        from api.app.agent.graph import ClaimSenseAgent
        agent=ClaimSenseAgent(data_dir)
        try: result=evaluate_live_agent(data_dir,agent)
        finally: agent.conn.close()
    print(json.dumps(result,indent=2,ensure_ascii=False))
