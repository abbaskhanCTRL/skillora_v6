"""Create a human-labelling sheet of resume/job pairs for validating the scorer.

Pairs are sampled across skill-overlap buckets so you get easy negatives, borderline cases and
strong matches (random sampling would give mostly irrelevant pairs). Humans fill `human_score`
(0-100 rubric below) and ideally 2 raters label each pair (`rater` column) to measure agreement.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
from pathlib import Path

from common import OUT, TAXONOMY_DIR, norm
from import_jobs import build_matcher

RUBRIC = ("0-20 unrelated | 21-40 weak | 41-60 partial, major gaps | 61-80 good, minor gaps | 81-100 strong fit. "
          "Judge ONLY skills/experience evidence in the resume vs the job text. Ignore name, gender, school prestige.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--resumes", default=str(OUT / "resumes.jsonl"))
    ap.add_argument("--jobs-csv", required=True, help="CSV with columns: job_id,title,description (export from DB or postings.csv)")
    ap.add_argument("--taxonomy", default=str(TAXONOMY_DIR / "skills.json"))
    ap.add_argument("--pairs", type=int, default=80)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=str(OUT / "labeling_sheet.csv"))
    args = ap.parse_args()

    rng = random.Random(args.seed)
    find = build_matcher(Path(args.taxonomy))
    resumes = [json.loads(l) for l in open(args.resumes, encoding="utf-8")]
    for r in resumes:
        r["skills"] = find(r["text"])
    jobs = []
    with open(args.jobs_csv, newline="", encoding="utf-8") as f:
        for j in csv.DictReader(f):
            j["skills"] = find(f"{j.get('title','')} {j.get('description','')}")
            if len(j["skills"]) >= 3:
                jobs.append(j)
    if not resumes or not jobs:
        raise SystemExit("Need resumes and jobs with detectable skills.")

    buckets = {"low": [], "mid": [], "high": []}
    for _ in range(args.pairs * 40):
        r, j = rng.choice(resumes), rng.choice(jobs)
        ov = len(r["skills"] & j["skills"]) / max(1, len(j["skills"]))
        b = "low" if ov < 0.2 else "mid" if ov < 0.6 else "high"
        buckets[b].append((r, j, ov))
    per = args.pairs // 3
    picked = []
    for b in buckets.values():
        rng.shuffle(b)
        picked += b[:per]
    rng.shuffle(picked)

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["pair_id", "resume_id", "job_id", "resume_text", "job_title", "job_text",
                    "overlap_hint", "rater", "human_score", "notes", "rubric"])
        for i, (r, j, ov) in enumerate(picked, 1):
            w.writerow([i, r["id"], j.get("job_id", ""), r["text"][:6000], j.get("title", ""),
                        j.get("description", "")[:4000], round(ov, 2), "", "", "", RUBRIC if i == 1 else ""])
    print(f"wrote {len(picked)} pairs -> {args.out}. Have 2 people label independently.")


if __name__ == "__main__":
    main()
