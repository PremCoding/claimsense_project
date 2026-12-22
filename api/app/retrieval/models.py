from pydantic import BaseModel
class Clause(BaseModel):
    clause_id: str; title: str; text: str; product: str
