import re
from pathlib import Path
from .models import Clause

def load_clauses(directory: Path) -> list[Clause]:
    clauses=[]
    for path in sorted((directory/"policy_wordings").glob("*.md")):
        product=path.stem
        text=path.read_text(encoding="utf-8")
        parts=re.split(r"(?m)^##\s+",text)
        for part in parts[1:]:
            lines=part.strip().splitlines()
            if not lines: continue
            m=re.match(r"([A-Z]+-\d+\.\d+)\s*(.*)",lines[0])
            if not m: continue
            clauses.append(Clause(clause_id=m.group(1),title=m.group(2).strip(),text="\n".join(lines[1:]).strip(),product=product))
    return clauses
