"""Centralized AI/ML artifact, taxonomy, extractor, prompt, and spec config version lineage."""
from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Dict

from app.core.config import settings

EMBEDDING_MODEL_VERSION = "all-MiniLM-L6-v2"
TAXONOMY_VERSION = "1.0"
EXTRACTOR_VERSION = "1.1-phase5"
PROMPT_VERSION = "copilot-v2"
ORCHESTRATOR_VERSION = "orchestrator-v2"

_CONSTANTS_PATH = Path(__file__).resolve().parents[2] / "spec" / "constants.yaml"
_DECISIONS_PATH = Path(__file__).resolve().parents[2] / "spec" / "decisions.yaml"


@lru_cache(maxsize=1)
def get_config_hash() -> str:
    h = hashlib.sha256()
    for p in (_CONSTANTS_PATH, _DECISIONS_PATH):
        if p.exists():
            h.update(p.read_bytes())
    h.update(
        f"{settings.SCORING_VERSION}|{EMBEDDING_MODEL_VERSION}|{TAXONOMY_VERSION}|{EXTRACTOR_VERSION}|{PROMPT_VERSION}".encode(
            "utf-8"
        )
    )
    return h.hexdigest()[:16]


def get_model_lineage_snapshot() -> Dict[str, str]:
    return {
        "scoring_version": settings.SCORING_VERSION,
        "embedding_model": EMBEDDING_MODEL_VERSION,
        "taxonomy_version": TAXONOMY_VERSION,
        "extractor_version": EXTRACTOR_VERSION,
        "prompt_version": PROMPT_VERSION,
        "orchestrator_version": ORCHESTRATOR_VERSION,
        "config_hash": get_config_hash(),
    }

