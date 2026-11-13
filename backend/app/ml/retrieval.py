"""
Hybrid Retrieval and Ranking Module
Combines dense vector similarity (all-MiniLM-L6-v2) with lexical full-text & canonical
skill coverage ranking using Reciprocal Rank Fusion (RRF, k=60 per spec/constants.yaml).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import numpy as np
import structlog
import yaml

logger = structlog.get_logger(__name__)

from app.ml.embeddings import cosine_similarity as list_cosine_similarity
from app.ml.embeddings import get_text_embedding, get_text_embeddings_batch

_CONSTANTS_PATH = Path(__file__).resolve().parents[2] / "spec" / "constants.yaml"


def _load_rrf_k() -> int:
    if _CONSTANTS_PATH.exists():
        try:
            raw = yaml.safe_load(_CONSTANTS_PATH.read_text(encoding="utf-8")) or {}
            return int((raw.get("retrieval") or {}).get("RETRIEVAL_RRF_K", 60))
        except (OSError, ValueError, TypeError) as exc:
            logger.warning("retrieval_spec_load_failed", error=str(exc))
    return 60


def cosine_similarity(v1: Sequence[float], v2: Sequence[float]) -> float:
    return list_cosine_similarity(list(v1), list(v2))


def lexical_score(query: str, doc_text: str) -> float:
    """Deterministic full-text token coverage ranking."""
    tokens = [t for t in re.findall(r"[a-z0-9+#.-]+", (query or "").lower()) if len(t) >= 2]
    if not tokens:
        return 0.0
    doc_lower = (doc_text or "").lower()
    matches = sum(1 for t in set(tokens) if t in doc_lower)
    return float(matches / len(set(tokens)))


def hybrid_rrf(
    dense_ranks: List[str],
    lexical_ranks: List[str],
    k: Optional[int] = None,
) -> List[Tuple[str, float]]:
    """
    Reciprocal Rank Fusion: RRF(d) = sum 1 / (k + rank(d)), 1-indexed rank.
    """
    rrf_k = int(k if k is not None else _load_rrf_k())
    scores: Dict[str, float] = {}

    for rank, doc_id in enumerate(dense_ranks):
        scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (rrf_k + rank + 1)

    for rank, doc_id in enumerate(lexical_ranks):
        scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (rrf_k + rank + 1)

    return sorted(scores.items(), key=lambda x: x[1], reverse=True)


def rank_documents_hybrid(
    query_text: str,
    documents: List[Dict[str, Any]],
    candidate_cids: Optional[Set[str]] = None,
    k: Optional[int] = None,
) -> Tuple[List[Dict[str, Any]], str]:
    """
    Ranks candidate job documents combining dense semantic similarity and lexical + canonical skill
    overlap via Reciprocal Rank Fusion (RRF).
    Each document dict expects: `id`, `text`, `canonical_ids` (set/list of canonical skill ids).
    """
    if not documents:
        return [], "empty"

    rrf_k = int(k if k is not None else _load_rrf_k())
    if not query_text.strip() and not candidate_cids:
        return [dict(d, rrf_score=0.0, retrieval_score=None, dense_score=None, lexical_score=0.0) for d in documents], "unranked"

    precomputed_dense = [d.get("dense_score") for d in documents]
    if all(s is not None for s in precomputed_dense):
        from app.ml.embeddings import embedding_mode
        mode = embedding_mode()
        dense_scores = np.asarray(precomputed_dense, dtype=np.float32)
    else:
        doc_vecs: List[Optional[List[float]]] = [d.get("embedding") for d in documents]
        missing_idx = [i for i, v in enumerate(doc_vecs) if not v and precomputed_dense[i] is None]
        if missing_idx:
            missing_texts = [documents[i].get("text", "") for i in missing_idx]
            computed_vecs, mode = get_text_embeddings_batch(missing_texts)
            for i, vec in zip(missing_idx, computed_vecs):
                doc_vecs[i] = vec
        else:
            from app.ml.embeddings import embedding_mode
            mode = embedding_mode()

        query_vec = get_text_embedding(query_text)

        # Vectorized cosine similarity computation using NumPy
        q_arr = np.asarray(query_vec, dtype=np.float32)
        q_norm = float(np.linalg.norm(q_arr))
        if q_norm > 0.0:
            q_unit = q_arr / q_norm
            mat = np.asarray([v if v else [0.0] * len(q_arr) for v in doc_vecs], dtype=np.float32)
            norms = np.linalg.norm(mat, axis=1, keepdims=True)
            norms[norms == 0.0] = 1.0
            dense_scores = (mat / norms) @ q_unit
            for i, ps in enumerate(precomputed_dense):
                if ps is not None:
                    dense_scores[i] = float(ps)
        else:
            dense_scores = np.zeros(len(documents), dtype=np.float32)

    cand_set = set(candidate_cids or ())
    scored_meta: Dict[str, Dict[str, Any]] = {}
    for idx, doc in enumerate(documents):
        did = str(doc["id"])
        d_score = float(dense_scores[idx])
        l_text = lexical_score(query_text, doc.get("text", ""))
        req_cids = set(doc.get("canonical_ids") or ())
        if cand_set and req_cids:
            c_overlap = len(cand_set & req_cids) / max(1, len(req_cids))
            l_combined = 0.45 * l_text + 0.55 * c_overlap
        else:
            l_combined = l_text
        scored_meta[did] = {"dense": d_score, "lexical": l_combined}

    dense_ranks = sorted([str(d["id"]) for d in documents], key=lambda x: scored_meta[x]["dense"], reverse=True)
    lexical_ranks = sorted([str(d["id"]) for d in documents], key=lambda x: scored_meta[x]["lexical"], reverse=True)

    fused = hybrid_rrf(dense_ranks, lexical_ranks, k=rrf_k)
    max_possible_rrf = 2.0 / (rrf_k + 1)
    by_id = {str(d["id"]): d for d in documents}

    ranked: List[Dict[str, Any]] = []
    for doc_id, rrf_val in fused:
        base = dict(by_id[doc_id])
        meta = scored_meta[doc_id]
        base["rrf_score"] = round(rrf_val, 6)
        base["retrieval_score"] = round(min(100.0, (rrf_val / max_possible_rrf) * 100.0), 1)
        base["dense_score"] = round(meta["dense"], 4)
        base["lexical_score"] = round(meta["lexical"], 4)
        ranked.append(base)

    return ranked, mode
