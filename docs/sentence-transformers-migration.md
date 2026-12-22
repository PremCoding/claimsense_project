# Sentence Transformers hybrid retrieval

ClaimSense uses `sentence-transformers` with `BAAI/bge-small-en-v1.5` for local dense embeddings, BM25 for lexical retrieval, and Reciprocal Rank Fusion (RRF) to combine rankings. The model cache is stored under `HF_HOME=/app/model_cache`.

The embedding model is downloaded on first startup. The API requires outbound internet access for that initial download unless the model cache is pre-populated. Policy text is embedded locally and is not sent to an external embedding API. If model initialization or query embedding fails, retrieval explicitly reports BM25 fallback.
