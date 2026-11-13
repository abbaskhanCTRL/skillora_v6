"""Prepare a resume test corpus from the Kaggle 'Resume Dataset' (Resume.csv: ID, Resume_str, Category)
or any CSV with a text column. Redacts obvious PII and writes JSONL for evaluation.

This is for EVALUATING extraction/scoring, not for training a product on other people's data.
Licence of the Kaggle resume set is not clearly stated; the resumes are scraped from livecareer.com.
Keep it local, do not redistribute, do not ship it. See docs/DATA_SOURCING_PLAN.md.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
from pathlib import Path

from common import DATASETS_DIR, OUT, RAW, pick

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?<!\d)(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{3}\)?[\s.-]?)\d{3}[\s.-]?\d{4}(?!\d)")
URL = re.compile(r"https?://\S+|www\.\S+|linkedin\.com/\S+|github\.com/\S+", re.IGNORECASE)
ZIP_STATE = re.compile(r"\b[A-Z]{2}\s\d{5}\b")


def redact(text: str) -> str:
    for rx, tag in ((EMAIL, "[EMAIL]"), (URL, "[URL]"), (PHONE, "[PHONE]"), (ZIP_STATE, "[LOCATION]")):
        text = rx.sub(tag, text)
    return text


def main():
    default_csv = DATASETS_DIR / "Resume and Job Description dataset" / "Resume.csv"
    if not default_csv.exists():
        default_csv = RAW / "resumes" / "Resume.csv"

    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", default=str(default_csv))
    ap.add_argument("--categories", default="INFORMATION-TECHNOLOGY,ENGINEERING,BUSINESS-DEVELOPMENT,DIGITAL-MEDIA")
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=str(OUT / "resumes.jsonl"))
    args = ap.parse_args()

    wanted = {c.strip().upper() for c in args.categories.split(",") if c.strip()}
    rows = []
    with open(args.csv, newline="", encoding="utf-8", errors="ignore") as f:
        for r in csv.DictReader(f):
            cat = pick(r, "Category").strip().upper()
            text = pick(r, "Resume_str", "text", "resume")
            if (not wanted or cat in wanted) and len(text) > 400:
                rows.append({"id": pick(r, "ID") or str(len(rows)), "category": cat, "text": redact(text)})
    random.Random(args.seed).shuffle(rows)
    rows = rows[: args.n]
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} redacted resumes -> {args.out}")
    print("Redaction is regex-only and WILL miss names. Review before sharing anything.")


if __name__ == "__main__":
    main()
