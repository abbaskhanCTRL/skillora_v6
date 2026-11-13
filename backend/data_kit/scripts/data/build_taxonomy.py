"""Build backend/data/taxonomy/skills.json from ESCO + O*NET (+ your existing curated seed).

Inputs (download manually, see docs/DATA_SOURCING_PLAN.md):
  data/raw/esco/skills_en.csv                      (ESCO v1.2.x, CSV, English)
  data/raw/esco/skillSkillRelations_en.csv         (optional, for "related" edges)
  data/raw/onet/Technology Skills.txt              (or "Software Skills.txt" in newer releases)

Output: one JSON file with canonical skills, aliases, sources, relations.
Licences: ESCO and O*NET require attribution. The output records `sources` per skill.
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict

from common import RAW, TAXONOMY_DIR, first_existing, norm, pick, write_json


def load_esco(path, relations_path, limit):
    skills = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            uri = pick(row, "conceptUri")
            label = pick(row, "preferredLabel").strip()
            if not uri or not label:
                continue
            alts = [a.strip() for a in pick(row, "altLabels").split("\n") if a.strip()]
            skills[uri] = {
                "name": label,
                "aliases": alts,
                "category": pick(row, "skillType") or None,
                "esco_uri": uri,
                "onet_code": None,
                "hot_technology": False,
                "sources": ["ESCO"],
            }
            if limit and len(skills) >= limit:
                break
    related = []
    if relations_path and relations_path.exists():
        with open(relations_path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                a, b = pick(row, "originalSkillUri"), pick(row, "relatedSkillUri")
                if a in skills and b in skills:
                    related.append({"source": skills[a]["name"], "target": skills[b]["name"],
                                    "type": pick(row, "relationType") or "related"})
    return skills, related


def load_onet(path):
    """Technology/Software skill examples. Column names are matched loosely because
    O*NET renames files and columns between releases; check the header you downloaded."""
    techs = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            name = pick(row, "Example", "Software Skill", "Technology Skill").strip()
            if not name:
                continue
            hot = pick(row, "Hot Technology").upper() == "Y"
            in_demand = pick(row, "In Demand").upper() == "Y"
            code = pick(row, "O*NET-SOC Code")
            t = techs.setdefault(norm(name), {"name": name, "codes": set(), "hot": False, "occupations": 0})
            t["codes"].add(code)
            t["hot"] = t["hot"] or hot or in_demand
            t["occupations"] += 1
    return techs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--esco-dir", default=str(RAW / "esco"))
    ap.add_argument("--onet-dir", default=str(RAW / "onet"))
    ap.add_argument("--esco-limit", type=int, default=0, help="0 = all")
    ap.add_argument("--min-onet-occupations", type=int, default=3,
                    help="drop O*NET tech examples used by fewer occupations (noise filter)")
    ap.add_argument("--out", default=str(TAXONOMY_DIR / "skills.json"))
    args = ap.parse_args()

    from pathlib import Path
    esco_dir, onet_dir = Path(args.esco_dir), Path(args.onet_dir)
    esco, related = load_esco(
        first_existing(esco_dir, "skills_en.csv"),
        esco_dir / "skillSkillRelations_en.csv",
        args.esco_limit,
    )
    onet = load_onet(first_existing(onet_dir, "Technology Skills.txt", "Software Skills.txt"))

    # Merge: O*NET tech names that match an ESCO label/alias enrich it; the rest become new skills.
    by_label = {}
    for uri, s in esco.items():
        by_label[norm(s["name"])] = uri
        for a in s["aliases"]:
            by_label.setdefault(norm(a), uri)

    merged = dict(esco)
    added = enriched = 0
    for key, t in onet.items():
        if t["occupations"] < args.min_onet_occupations and not t["hot"]:
            continue
        uri = by_label.get(key)
        code = sorted(t["codes"])[0] if t["codes"] else None
        if uri:
            s = merged[uri]
            s["onet_code"] = code
            s["hot_technology"] = s["hot_technology"] or t["hot"]
            if "O*NET" not in s["sources"]:
                s["sources"].append("O*NET")
            enriched += 1
        else:
            merged[f"onet:{key}"] = {
                "name": t["name"], "aliases": [], "category": "technology",
                "esco_uri": None, "onet_code": code, "hot_technology": t["hot"],
                "sources": ["O*NET"],
            }
            added += 1

    # Optional: keep your hand-curated aliases (e.g. "k8s" -> Kubernetes) from the old seed.
    try:
        from app.ml.taxonomy import SEED_TAXONOMY  # type: ignore
        by_name = {norm(s["name"]): k for k, s in merged.items()}
        for name, meta in SEED_TAXONOMY.items():
            k = by_name.get(norm(name))
            if k is None:
                k = f"seed:{norm(name)}"
                merged[k] = {"name": name, "aliases": [], "category": meta.get("category"),
                             "esco_uri": None, "onet_code": meta.get("onet_code"),
                             "hot_technology": False, "sources": ["curated"]}
            for a in meta.get("aliases", []):
                if a not in merged[k]["aliases"]:
                    merged[k]["aliases"].append(a)
            if "curated" not in merged[k]["sources"]:
                merged[k]["sources"].append("curated")
    except Exception as e:  # seed import is optional
        print(f"[warn] curated seed not merged: {e}")

    # Alias collisions are a real matching bug source: report them instead of hiding them.
    owners = defaultdict(set)
    for k, s in merged.items():
        for a in [s["name"], *s["aliases"]]:
            owners[norm(a)].add(k)
    collisions = {a: sorted(v) for a, v in owners.items() if len(v) > 1}

    out = {
        "version": "1",
        "attribution": [
            "ESCO: (c) European Union, used under the ESCO licence. https://esco.ec.europa.eu",
            "O*NET: O*NET Database by the U.S. Department of Labor, ETA, used under CC BY 4.0.",
        ],
        "skills": list(merged.values()),
        "relations": related,
        "alias_collisions": collisions,
    }
    write_json(Path(args.out), out)
    print(f"skills={len(merged)} (esco={len(esco)}, onet_added={added}, onet_enriched={enriched}) "
          f"relations={len(related)} alias_collisions={len(collisions)} -> {args.out}")


if __name__ == "__main__":
    main()
