"""Build backend/data/taxonomy/skills.json from ESCO + O*NET + seed_skills.csv + job_skills.csv dataset.

Outputs:
  backend/data/taxonomy/skills.json
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

from common import DATASETS_DIR, RAW, TAXONOMY_DIR, first_existing, norm, pick, write_json


def load_seed_csv(path: Path) -> tuple[dict, list]:
    skills = {}
    relations = []
    if not path.exists():
        return skills, relations

    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            name = pick(row, "canonical_name", "name").strip()
            if not name:
                continue
            cat = pick(row, "category") or "General"
            alts = [a.strip() for a in pick(row, "aliases").split(",") if a.strip()]
            esco = pick(row, "esco_id") or None
            onet = pick(row, "onet_id") or None
            prereqs = [p.strip() for p in pick(row, "prerequisites").split(";") if p.strip()]
            related = [r.strip() for r in pick(row, "related_skills").split(";") if r.strip()]

            skills[norm(name)] = {
                "name": name,
                "canonical_id": norm(name).replace(" ", "_").replace(".", "").replace("+", "p").replace("#", "sharp"),
                "aliases": alts,
                "category": cat,
                "esco_uri": esco,
                "onet_code": onet,
                "hot_technology": True,
                "prerequisites": prereqs,
                "related": related,
                "sources": ["curated_seed"],
            }
            for rel in related:
                relations.append({"source": name, "target": rel, "type": "related"})
            for pre in prereqs:
                relations.append({"source": pre, "target": name, "type": "prerequisite"})

    return skills, relations


def load_esco_if_exists(esco_dir: Path, limit: int = 0) -> tuple[dict, list]:
    skills, related = {}, []
    try:
        sp = first_existing(esco_dir, "skills_en.csv")
        with open(sp, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                uri = pick(row, "conceptUri")
                label = pick(row, "preferredLabel").strip()
                if not uri or not label:
                    continue
                alts = [a.strip() for a in pick(row, "altLabels").split("\n") if a.strip()]
                skills[norm(label)] = {
                    "name": label,
                    "canonical_id": norm(label).replace(" ", "_"),
                    "aliases": alts,
                    "category": pick(row, "skillType") or "General",
                    "esco_uri": uri,
                    "onet_code": None,
                    "hot_technology": False,
                    "sources": ["ESCO"],
                }
                if limit and len(skills) >= limit:
                    break
        rp = esco_dir / "skillSkillRelations_en.csv"
        if rp.exists():
            with open(rp, newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    a, b = pick(row, "originalSkillUri"), pick(row, "relatedSkillUri")
                    related.append({"source": a, "target": b, "type": pick(row, "relationType") or "related"})
    except (FileNotFoundError, Exception):
        pass
    return skills, related


def load_top_dataset_skills(dataset_skills_path: Path, min_frequency: int = 5) -> dict:
    top_skills = {}
    if not dataset_skills_path.exists():
        return top_skills

    counts = Counter()
    with open(dataset_skills_path, newline="", encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f)
        for r in reader:
            raw = r.get("job_skills", "")
            if raw:
                for s in raw.split(","):
                    s = s.strip()
                    if len(s) >= 2 and not s.isdigit():
                        counts[s] += 1

    for skill_name, count in counts.most_common(600):
        if count >= min_frequency:
            n = norm(skill_name)
            top_skills[n] = {
                "name": skill_name,
                "canonical_id": n.replace(" ", "_").replace(".", "").replace("+", "p").replace("#", "sharp"),
                "aliases": [],
                "category": "Technology" if any(w in n for w in ["engineer", "data", "cloud", "developer", "sql", "ai", "ml", "python", "aws"]) else "Industry",
                "esco_uri": None,
                "onet_code": None,
                "hot_technology": count > 100,
                "frequency": count,
                "sources": ["market_dataset"],
            }
    return top_skills


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed-csv", default=str(TAXONOMY_DIR / "seed_skills.csv"))
    ap.add_argument("--esco-dir", default=str(RAW / "esco"))
    ap.add_argument("--dataset-skills", default=str(DATASETS_DIR / "DataScience Job Postings and Skills Dataset" / "job_skills.csv"))
    ap.add_argument("--out", default=str(TAXONOMY_DIR / "skills.json"))
    args = ap.parse_args()

    # 1. Start with curated seed
    seed_skills, relations = load_seed_csv(Path(args.seed_csv))

    # 2. Add SEED_SKILLS_DATA from app.ml.taxonomy if available
    try:
        from app.ml.taxonomy import SEED_SKILLS_DATA
        for item in SEED_SKILLS_DATA:
            n = norm(item["name"])
            if n in seed_skills:
                for a in item.get("aliases", []):
                    if a not in seed_skills[n]["aliases"]:
                        seed_skills[n]["aliases"].append(a)
                for r in item.get("related", []):
                    if r not in seed_skills[n].get("related", []):
                        seed_skills[n].setdefault("related", []).append(r)
            else:
                seed_skills[n] = {
                    "name": item["name"],
                    "canonical_id": item.get("canonical_id", n.replace(" ", "_")),
                    "aliases": item.get("aliases", []),
                    "category": item.get("category", "General"),
                    "esco_uri": None,
                    "onet_code": None,
                    "hot_technology": True,
                    "prerequisites": item.get("prerequisites", []),
                    "related": item.get("related", []),
                    "sources": ["seed_taxonomy"],
                }
    except Exception as e:
        print(f"[info] SEED_SKILLS_DATA merge notice: {e}")

    # 3. Add ESCO if exists
    esco_skills, esco_rel = load_esco_if_exists(Path(args.esco_dir))
    for k, v in esco_skills.items():
        if k not in seed_skills:
            seed_skills[k] = v
    relations.extend(esco_rel)

    # 4. Enrich with top skills from DataSets
    ds_skills = load_top_dataset_skills(Path(args.dataset_skills), min_frequency=5)
    for k, v in ds_skills.items():
        if k in seed_skills:
            if "market_dataset" not in seed_skills[k]["sources"]:
                seed_skills[k]["sources"].append("market_dataset")
            seed_skills[k]["hot_technology"] = seed_skills[k]["hot_technology"] or v["hot_technology"]
        else:
            seed_skills[k] = v

    # 5. Check alias collisions
    owners = defaultdict(set)
    for k, s in seed_skills.items():
        for a in [s["name"], *s.get("aliases", [])]:
            owners[norm(a)].add(k)
    collisions = {a: sorted(v) for a, v in owners.items() if len(v) > 1}

    out = {
        "version": "1.0",
        "attribution": [
            "ESCO: European Commission skills classification",
            "O*NET: U.S. Department of Labor, Employment and Training Administration",
            "DataScience Skills Dataset: real market job postings",
        ],
        "skills": list(seed_skills.values()),
        "relations": relations,
        "alias_collisions": collisions,
    }

    out_path = Path(args.out)
    write_json(out_path, out)
    print(f"Built taxonomy: {len(seed_skills)} canonical skills, {len(relations)} relations, {len(collisions)} alias collisions -> {out_path}")


if __name__ == "__main__":
    main()
