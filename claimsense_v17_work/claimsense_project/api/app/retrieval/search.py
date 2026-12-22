"""Hybrid policy retrieval: BM25 lexical search + local Sentence Transformers embeddings.

Embeddings are generated locally; Reciprocal Rank Fusion combines both rankings.
"""
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

from .loader import load_clauses

DEFAULT_EMBEDDING_MODEL = "BAAI/bge-small-en-v1.5"


class PolicyRetriever:
    def __init__(self, data_dir: Path, embedding_model: str = DEFAULT_EMBEDDING_MODEL,
                 embedder: Any = None, require_embeddings: bool = False):
        self.clauses = load_clauses(data_dir)
        self.docs = [self._tok(c.clause_id + " " + c.title + " " + c.text) for c in self.clauses]
        self.avgdl = sum(map(len, self.docs)) / max(len(self.docs), 1)
        self.df = Counter(t for doc in self.docs for t in set(doc))
        self.embedding_model = embedding_model
        self.embedder = embedder
        self.embedding_status = "not_initialized"
        self.doc_vectors = []
        try:
            if self.embedder is None:
                from sentence_transformers import SentenceTransformer
                self.embedder = SentenceTransformer(embedding_model)
            passages = [
                f"passage: {c.clause_id} {c.title}. {c.text}" for c in self.clauses
            ]
            self.doc_vectors = self.embedder.encode(
                passages, normalize_embeddings=True, convert_to_numpy=True,
                show_progress_bar=False
            )
            self.embedding_status = "ready"
        except Exception as exc:
            self.embedding_status = f"unavailable: {type(exc).__name__}: {exc}"
            if require_embeddings:
                raise RuntimeError(f"Hybrid retrieval embedding model unavailable: {self.embedding_status}") from exc

    @staticmethod
    def _tok(s):
        return re.findall(r"[a-z0-9]+", s.lower())

    def _score(self, q, doc):
        tf = Counter(doc); n = len(self.docs); score = 0.0
        for term in set(q):
            if term not in tf: continue
            idf = math.log(1 + (n - self.df[term] + .5) / (self.df[term] + .5))
            freq = tf[term]
            score += idf * (freq * 2.5) / (freq + 1.5 * (.25 + .75 * len(doc) / max(self.avgdl, 1)))
        return score

    @staticmethod
    def _cosine(a, b):
        dot = sum(float(x) * float(y) for x, y in zip(a, b))
        na = math.sqrt(sum(float(x) ** 2 for x in a)); nb = math.sqrt(sum(float(y) ** 2 for y in b))
        return dot / (na * nb) if na and nb else 0.0

    def search_clauses(self, query: str, product: str | None = None, k: int = 5):
        candidates = [(i, c) for i, c in enumerate(self.clauses)
                      if product is None or c.product in (product, "GENERAL")]
        if not candidates or k <= 0: return []
        bm25_scores = {i: self._score(self._tok(query), self.docs[i]) for i, _ in candidates}
        bm25_rank = sorted(candidates, key=lambda x: bm25_scores[x[0]], reverse=True)
        dense_scores = {}
        dense_rank = []
        if self.embedding_status == "ready" and len(self.doc_vectors) > 0:
            try:
                qvec = self.embedder.encode(
                    [f"query: {query}"], normalize_embeddings=True,
                    convert_to_numpy=True, show_progress_bar=False
                )[0]
                dense_scores = {i: self._cosine(qvec, self.doc_vectors[i]) for i, _ in candidates}
                dense_rank = sorted(candidates, key=lambda x: dense_scores[x[0]], reverse=True)
            except Exception as exc:
                self.embedding_status = f"query_failed: {type(exc).__name__}: {exc}"
        # Reciprocal Rank Fusion prevents either score scale dominating the result.
        fused = {}
        for rank, (i, _) in enumerate(bm25_rank, 1): fused[i] = fused.get(i, 0) + 1 / (60 + rank)
        for rank, (i, _) in enumerate(dense_rank, 1): fused[i] = fused.get(i, 0) + 1 / (60 + rank)
        ranked = sorted(candidates, key=lambda x: fused.get(x[0], 0), reverse=True)[:k]
        mode = "Hybrid BM25 + Sentence Transformers dense (RRF)" if dense_rank else "BM25 fallback (embedding unavailable)"
        return [{"clause_id": c.clause_id, "title": c.title, "text": c.text,
                 "score": round(fused.get(i, 0), 6), "bm25_score": round(bm25_scores[i], 4),
                 "dense_score": round(dense_scores.get(i, 0), 4), "retrieval_mode": mode}
                for i, c in ranked]
