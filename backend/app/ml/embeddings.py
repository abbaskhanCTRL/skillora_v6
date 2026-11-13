import os
import math
import hashlib
from functools import lru_cache
from typing import Dict, List, Optional, Tuple

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

_model = None
_model_failed = False
_DOC_EMBEDDING_CACHE: Dict[str, List[float]] = {}


def get_embedding_model():
    global _model, _model_failed
    if _model_failed:
        return None
    if _model is None:
        try:
            from sentence_transformers import SentenceTransformer

            _model = SentenceTransformer("all-MiniLM-L6-v2", local_files_only=True)
        except Exception:
            _model_failed = True
            _model = None
    return _model


def embedding_mode() -> str:
    return "all-MiniLM-L6-v2" if get_embedding_model() is not None else "deterministic_hash_degraded"


def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def _deterministic_hash_embedding(text: str, dim: int = 384) -> List[float]:
    vec = [0.0] * dim
    words = text.lower().split()
    if not words:
        return vec
    for i, word in enumerate(words):
        h = int(hashlib.md5(word.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        vec[idx] += 1.0 / (1.0 + math.log(i + 1))
    norm = math.sqrt(sum(x * x for x in vec)) or 1.0
    return [x / norm for x in vec]


def get_text_embedding(text: str) -> List[float]:
    """Generates a cached 384-dimensional embedding vector using local all-MiniLM-L6-v2 (or explicit degraded hash)."""
    key = (text or "").strip()
    if not key:
        return [0.0] * 384
    if key in _DOC_EMBEDDING_CACHE:
        return _DOC_EMBEDDING_CACHE[key]

    model = get_embedding_model()
    if model is not None:
        try:
            emb = model.encode(key, convert_to_numpy=True).tolist()
            if len(_DOC_EMBEDDING_CACHE) < 8192:
                _DOC_EMBEDDING_CACHE[key] = emb
            return emb
        except Exception as exc:
            import structlog

            structlog.get_logger().debug("model_encode_failed_fallback_to_hash", error=str(exc))

    emb = _deterministic_hash_embedding(key)
    if len(_DOC_EMBEDDING_CACHE) < 8192:
        _DOC_EMBEDDING_CACHE[key] = emb
    return emb


def get_text_embeddings_batch(texts: List[str]) -> Tuple[List[List[float]], str]:
    """Batch-encodes texts while reusing cached vectors and reporting explicit embedding provenance."""
    mode = embedding_mode()
    if not texts:
        return [], mode
    missing_indices: List[int] = []
    missing_texts: List[str] = []
    out: List[Optional[List[float]]] = [None] * len(texts)

    for idx, t in enumerate(texts):
        key = (t or "").strip()
        if not key:
            out[idx] = [0.0] * 384
        elif key in _DOC_EMBEDDING_CACHE:
            out[idx] = _DOC_EMBEDDING_CACHE[key]
        else:
            missing_indices.append(idx)
            missing_texts.append(key)

    if missing_texts:
        model = get_embedding_model()
        if model is not None:
            try:
                encoded = model.encode(missing_texts, convert_to_numpy=True, batch_size=64)
                for idx, vec in zip(missing_indices, encoded):
                    v_list = vec.tolist()
                    out[idx] = v_list
                    if len(_DOC_EMBEDDING_CACHE) < 8192:
                        _DOC_EMBEDDING_CACHE[(texts[idx] or "").strip()] = v_list
            except Exception:
                mode = "deterministic_hash_degraded"
                for idx in missing_indices:
                    out[idx] = _deterministic_hash_embedding(texts[idx])
        else:
            for idx in missing_indices:
                out[idx] = _deterministic_hash_embedding(texts[idx])

    return [v if v is not None else [0.0] * 384 for v in out], mode
