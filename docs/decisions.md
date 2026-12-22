# Architecture decisions
1. LangGraph owns orchestration and checkpoint/resume; no hand-chained agent calls.
2. BM25 is the baseline retriever; embeddings are optional future measured enhancement.
3. Fraud, precedence, documents and payout are deterministic.
4. GPT-4o-mini is limited to narrative exclusion interpretation and rationale.
5. Human approval is mandatory for COVERED and NOT_COVERED writes.
6. MCP outbox is an audit representation, not a real payment or messaging integration.
7. Synthetic data only; ground_truth is evaluation-only.
