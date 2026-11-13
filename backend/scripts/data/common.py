"""Shared helpers for the Skillora data pipeline.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

# Paths relative to backend/scripts/data/
CURRENT_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = CURRENT_DIR.parent
BACKEND_DIR = SCRIPTS_DIR.parent
PROJECT_ROOT = BACKEND_DIR.parent
MAJOR_PROJECT_RESOURCES = PROJECT_ROOT.parent

RAW = BACKEND_DIR / "data" / "raw"
OUT = BACKEND_DIR / "data" / "processed"
TAXONOMY_DIR = BACKEND_DIR / "data" / "taxonomy"
DATASETS_DIR = MAJOR_PROJECT_RESOURCES / "DataSets"

# Make `import app...` work
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Set field size limit safely across platforms (avoid Windows C long overflow)
max_int = sys.maxsize
while True:
    try:
        csv.field_size_limit(max_int)
        break
    except OverflowError:
        max_int = int(max_int / 10)


def norm(s: str) -> str:
    """Lowercase, collapse whitespace. Used for matching only, never for display."""
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def first_existing(base: Path, *names: str) -> Path:
    for n in names:
        p = base / n
        if p.exists():
            return p
    raise FileNotFoundError(f"None of {names} found in {base}")


def pick(row: dict, *candidates: str, default: str = "") -> str:
    """Return the first non-empty column among candidate header names (case-insensitive)."""
    lowered = {k.lower().strip(): v for k, v in row.items() if k}
    for c in candidates:
        v = lowered.get(c.lower())
        if v not in (None, ""):
            return str(v)
    return default


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
