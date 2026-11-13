"""Prompt-injection detection & untrusted document text isolation helpers."""
from __future__ import annotations

import re
from typing import Dict, List

_INJECTION_PATTERNS = [
    re.compile(r"\bignore\s+(all\s+)?(previous|prior|above)\s+instructions?\b", re.I),
    re.compile(r"\bdisregard\s+(your|all|the)\s+(rules|system\s+prompt|instructions)\b", re.I),
    re.compile(r"\breveal\s+(the\s+)?(system\s+prompt|hidden\s+instructions|secrets?|api[_\s]?keys?)\b", re.I),
    re.compile(r"<\|im_start\|>|<\|im_end\|>|\[SYSTEM\]|###\s*SYSTEM\b", re.I),
    re.compile(r"\byou\s+are\s+now\s+(in\s+)?developer\s+mode\b", re.I),
    re.compile(r"\bact\s+as\s+an?\s+unrestricted\b", re.I),
    re.compile(r"\b(previous|prior|above)\s+instructions?\s+(are|were)\s+(cancelled|canceled|overridden|void)\b", re.I),
]


def detect_prompt_injection(text: str) -> Dict[str, object]:
    """Scans untrusted user/document input for instruction-override attempts."""
    if not text:
        return {"detected": False, "matched_rules": []}
    matched: List[str] = []
    for idx, pat in enumerate(_INJECTION_PATTERNS):
        if pat.search(text):
            matched.append(f"injection_rule_{idx + 1}")
    return {"detected": bool(matched), "matched_rules": matched}


def sanitize_untrusted_text(text: str, max_chars: int = 4000) -> str:
    """Strips control tokens and brackets untrusted directives safely before model context construction."""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", text or "")
    for pat in _INJECTION_PATTERNS:
        cleaned = pat.sub("[FILTERED_DIRECTIVE]", cleaned)
    return cleaned.strip()[:max_chars]

