"""Compare Skillora's scorer to human labels. Prints Spearman rho, MAE and inter-rater agreement.

Input: the labelling sheet after humans fill `rater` + `human_score` (one or more rows per pair_id).
The scorer is called through the real `compute_readiness_5d`, using taxonomy-matched skills for both sides.
Replace `predict()` with your real pipeline once the matcher/embeddings are wired in.
"""
from __future__ import annotations

import argparse
import csv
import statistics as st
from collections import defaultdict
from pathlib import Path

from common import OUT, TAXONOMY_DIR
from import_jobs import build_matcher


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(a, b):
    ra, rb = ranks(a), ranks(b)
    ma, mb = st.mean(ra), st.mean(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return num / den if den else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", default=str(OUT / "labeling_sheet_labelled.csv"))
    ap.add_argument("--taxonomy", default=str(TAXONOMY_DIR / "skills.json"))
    ap.add_argument("--min-rho", type=float, default=0.6, help="exit non-zero below this (CI gate)")
    args = ap.parse_args()

    from app.ml.scoring import compute_readiness_5d  # noqa
    find = build_matcher(Path(args.taxonomy))

    labels = defaultdict(list)
    rows = {}
    with open(args.sheet, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["human_score"].strip():
                labels[r["pair_id"]].append(float(r["human_score"]))
                rows[r["pair_id"]] = r

    human, pred, spread = [], [], []
    for pid, scores in labels.items():
        r = rows[pid]
        cand = sorted(find(r["resume_text"]))
        req = sorted(find(f"{r['job_title']} {r['job_text']}"))
        if not req:
            continue
        s = compute_readiness_5d(candidate_skills=cand, proficiencies={}, job_required_skills=req,
                                 job_optional_skills=[])["overall_readiness"]
        human.append(st.mean(scores)); pred.append(s)
        if len(scores) > 1:
            spread.append(abs(scores[0] - scores[1]))

    if len(human) < 20:
        raise SystemExit(f"Only {len(human)} labelled pairs; need >= 20 (aim for 80+).")
    rho = spearman(human, pred)
    mae = st.mean(abs(h - p) for h, p in zip(human, pred))
    print(f"pairs={len(human)}  spearman_rho={rho:.3f}  MAE={mae:.1f} points")
    if spread:
        print(f"inter-rater mean abs diff={st.mean(spread):.1f} points over {len(spread)} double-labelled pairs "
              f"(if this is large, your rubric is the bottleneck, not the model)")
    raise SystemExit(0 if rho >= args.min_rho else 1)


if __name__ == "__main__":
    main()
