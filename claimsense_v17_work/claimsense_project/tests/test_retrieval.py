from pathlib import Path
from api.app.retrieval.search import PolicyRetriever

class FakeEmbedder:
    def encode(self, texts, **kwargs):
        if isinstance(texts, str):
            texts = [texts]
        return [[1.0, 0.0] if "alcohol" in t.lower() else [0.0, 1.0] for t in texts]

def make_data(tmp_path):
    d=tmp_path/"policy_wordings"; d.mkdir()
    (d/"MOTOR.md").write_text("# Motor\n## MOTOR-4.1 Alcohol exclusion\nNo cover while intoxicated.\n\n## MOTOR-4.2 Flood cover\nCover for flood damage.\n")
    return tmp_path

def test_retrieval_keeps_clause_ids(tmp_path):
    r=PolicyRetriever(make_data(tmp_path), embedder=FakeEmbedder())
    hits=r.search_clauses("alcohol exclusion", "MOTOR")
    assert hits and hits[0]["clause_id"]=="MOTOR-4.1"
    assert "Hybrid" in hits[0]["retrieval_mode"]
    assert hits[0]["dense_score"] > 0

def test_bm25_fallback_is_explicit(tmp_path):
    r=PolicyRetriever(make_data(tmp_path), embedding_model="invalid", embedder=object())
    hits=r.search_clauses("flood", "MOTOR")
    assert hits and hits[0]["clause_id"]=="MOTOR-4.2"
    assert "fallback" in hits[0]["retrieval_mode"].lower()


def test_retrieval_accepts_numpy_embedding_matrix(tmp_path):
    """SentenceTransformer.encode returns a NumPy matrix by default."""
    import numpy as np

    class NumpyEmbedder:
        def encode(self, texts, **kwargs):
            if isinstance(texts, str):
                texts = [texts]
            return np.asarray([
                [1.0, 0.0] if "alcohol" in t.lower() else [0.0, 1.0]
                for t in texts
            ], dtype=float)

    retriever = PolicyRetriever(make_data(tmp_path), embedder=NumpyEmbedder())
    hits = retriever.search_clauses("alcohol exclusion", "MOTOR")
    assert hits
    assert hits[0]["clause_id"] == "MOTOR-4.1"
    assert "Hybrid" in hits[0]["retrieval_mode"]
