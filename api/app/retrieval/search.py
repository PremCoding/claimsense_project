import math, re
from collections import Counter
from pathlib import Path
from .loader import load_clauses

class PolicyRetriever:
    """Small dependency-free BM25 index with product-aware filtering."""
    def __init__(self, data_dir: Path):
        self.clauses=load_clauses(data_dir)
        self.docs=[self._tok(c.clause_id+" "+c.title+" "+c.text) for c in self.clauses]
        self.avgdl=sum(map(len,self.docs))/max(len(self.docs),1)
        self.df=Counter(t for doc in self.docs for t in set(doc))
    def _tok(self,s): return re.findall(r"[a-z0-9]+",s.lower())
    def _score(self,q,doc):
        tf=Counter(doc); n=len(self.docs); score=0.0
        for term in set(q):
            if term not in tf: continue
            idf=math.log(1+(n-self.df[term]+.5)/(self.df[term]+.5))
            freq=tf[term]; score += idf*(freq*2.5)/(freq+1.5*(.25+.75*len(doc)/max(self.avgdl,1)))
        return score
    def search_clauses(self,query: str,product: str|None=None,k: int=5):
        q=self._tok(query)
        candidates=[(i,c) for i,c in enumerate(self.clauses) if product is None or c.product in (product,"GENERAL")]
        ranked=sorted(candidates,key=lambda x:self._score(q,self.docs[x[0]]),reverse=True)[:k]
        return [{"clause_id":c.clause_id,"title":c.title,"text":c.text,"score":round(self._score(q,self.docs[i]),4)} for i,c in ranked]
