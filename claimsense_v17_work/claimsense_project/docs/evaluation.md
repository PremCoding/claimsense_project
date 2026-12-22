# ClaimSense evaluation

## Datasets

- Ground truth: `data/ground_truth.jsonl` (60 labelled claim cases).
- Golden set: `eval/golden_set.jsonl` (60 records; currently aligned to the supplied ground truth).
- The ground-truth file is evaluation-only and must never be loaded by runtime agent nodes.

## Commands

Run the deterministic rules baseline (not live-agent performance):

```powershell
python -m eval.harness --data data --mode baseline
```

Validate ground-truth and golden-set integrity: 

```powershell
python -m eval.harness --data data --mode integrity
```

Run the actual LangGraph agent through the labelled claims, using read-only MCP calls and suppressing all MCP writes:

```powershell
python -m eval.harness --data data --mode live
```

The live run requires the configured MCP server and its read token to be available. The evaluation-only path bypasses the human approval interrupt and then suppresses writes in the action node. It does not approve or execute a real claim action.

## Metrics

The live report includes decision accuracy, covered payout accuracy within INR 1, primary clause accuracy, missing-document exact match, fraud referral precision/recall, citation validity against retrieved clause IDs, primary-clause citation rate, injection-case decision accuracy, single-indicator false referrals, PII leakage cases, write-suppression status, latency, and token usage.

The integrity self-test is expected to be 100% because it compares the labelled file with itself. The supplied golden set currently mirrors the 60-row ground truth file; therefore its 100% integrity result is not evidence of model performance or independent test-set quality. The deterministic baseline excludes narrative-only LLM interpretation. Do not report either integrity or baseline figures as live-agent scores.
