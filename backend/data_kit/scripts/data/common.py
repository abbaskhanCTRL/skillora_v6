"""Shared helpers for the Skillora data pipeline. Run scripts from the repo root:
    python scripts/data/<script>.py --help
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
TAXONOMY_DIR = ROOT / "backend" / "data" / "taxonomy"

# Make `import app...` work when scripts are run from the repo root.
sys.path.insert(0, str(ROOT / "backend"))

csv.field_size_limit(sys.maxsize)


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
