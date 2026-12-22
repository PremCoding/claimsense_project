from pathlib import Path
from api.app.retrieval.search import PolicyRetriever

def test_retrieval_keeps_clause_ids(tmp_path):
    d=tmp_path/"policy_wordings";d.mkdir();(d/"MOTOR.md").write_text("# Motor\n## MOTOR-4.1 Alcohol exclusion\nNo cover while intoxicated.\n")
    r=PolicyRetriever(tmp_path);hits=r.search_clauses("alcohol exclusion", "MOTOR")
    assert hits and hits[0]["clause_id"]=="MOTOR-4.1"
