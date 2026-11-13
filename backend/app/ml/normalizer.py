from typing import Optional, Tuple
from app.ml.taxonomy import taxonomy_service

class NormalizedSkill:
    def __init__(self, canonical_id: str, canonical_name: str, method: str):
        self.canonical_id = canonical_id
        self.canonical_name = canonical_name
        self.method = method

def normalize_skill(term: str) -> Optional[NormalizedSkill]:
    """
    Normalizes a skill term to its canonical identity using taxonomy_service.
    Returns NormalizedSkill or None.
    """
    res = taxonomy_service.normalize_skill(term)
    if res:
        cid, name, method = res
        return NormalizedSkill(canonical_id=cid, canonical_name=name, method=method)
    return None

