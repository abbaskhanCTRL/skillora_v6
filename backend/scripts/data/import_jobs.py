"""Load public job postings and requirements from real dataset into PostgreSQL.
Postings are tagged source='market_feed', tenant_id=NULL, is_public=True.
Also derives market trends per role and skill.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from common import DATASETS_DIR, RAW, TAXONOMY_DIR, norm, pick
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.ml.taxonomy import taxonomy_service
from app.services.job_ingestion import parse_explicit_salary_from_text, parse_explicit_years_required


def build_matcher(taxonomy_path: Path):
    if not taxonomy_path.exists():
        return lambda text: set(), {}

    data = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    terms = {}
    skill_canonical_map = {}
    for s in data["skills"]:
        s_name = s["name"]
        c_id = s.get("canonical_id") or norm(s_name).replace(" ", "_")
        skill_canonical_map[s_name] = c_id
        for t in [s_name, *s.get("aliases", [])]:
            t = t.strip()
            if len(t) >= 3:
                terms.setdefault(norm(t), s_name)

    # Longest-first alternation
    pattern = re.compile(
        r"(?<![A-Za-z0-9+#.])(" + "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True)) + r")(?![A-Za-z0-9+#])",
        re.IGNORECASE,
    )

    def find(text: str) -> set[str]:
        if not text:
            return set()
        return {terms[norm(m)] for m in pattern.findall(text)}

    return find, skill_canonical_map


def infer_years(text: str) -> float | None:
    """Extracts years ONLY when explicitly stated in the posting text (no fabrication)."""
    return parse_explicit_years_required(text)


def extract_salary(text: str) -> dict | None:
    """Extracts salary band ONLY when explicitly present in text; otherwise returns None."""
    smin, smax, scur, sper, ssrc = parse_explicit_salary_from_text(text)
    if smin is None:
        return None
    return {"min": smin, "max": smax, "currency": scur, "period": sper, "source": ssrc}


def classify_role(title: str) -> str:
    t = (title or "").lower()
    if any(k in t for k in ["machine learning", "ml ", "mlops", "ai ", "deep learning", "nlp"]):
        return "Machine Learning Engineer"
    if any(k in t for k in ["data engineer", "data architect", "etl", "database admin", "dba", "lakehouse"]):
        return "Data Engineer"
    if any(k in t for k in ["data scientist", "research scientist", "statistician"]):
        return "Data Scientist"
    if any(k in t for k in ["data analyst", "bi analyst", "analytics engineer", "business intelligence", "tableau"]):
        return "Data Analyst"
    if any(k in t for k in ["software engineer", "backend", "full stack", "frontend", "developer"]):
        return "Software Engineer"
    return "Data Professional"


# Removed hardcoded salary_for_role_and_level; extract_salary() is used instead when postings state salary.


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-dir", default=str(DATASETS_DIR / "DataScience Job Postings and Skills Dataset"))
    ap.add_argument("--taxonomy", default=str(TAXONOMY_DIR / "skills.json"))
    ap.add_argument("--limit", type=int, default=5000, help="maximum postings to load into jobs table (0=all)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    d = Path(args.dataset_dir)
    postings_csv = d / "job_postings.csv"
    skills_csv = d / "job_skills.csv"
    summary_csv = d / "job_summary.csv"

    if not postings_csv.exists():
        raise FileNotFoundError(f"Missing {postings_csv}")

    find, skill_canonical_map = build_matcher(Path(args.taxonomy))

    # 1. Load skill mappings per job_link if job_skills.csv exists
    skills_by_link = defaultdict(set)
    if skills_csv.exists():
        print(f"Reading skill tags from {skills_csv.name}...")
        with open(skills_csv, newline="", encoding="utf-8", errors="ignore") as f:
            reader = csv.DictReader(f)
            for r in reader:
                link = r.get("job_link")
                raw = r.get("job_skills", "")
                if link and raw:
                    for s in raw.split(","):
                        s = s.strip()
                        if s:
                            skills_by_link[link].add(s)

    # 2. Load summaries per job_link if job_summary.csv exists
    summaries_by_link = {}
    if summary_csv.exists():
        print(f"Reading summaries from {summary_csv.name}...")
        with open(summary_csv, newline="", encoding="utf-8", errors="ignore") as f:
            reader = csv.DictReader(f)
            for r in reader:
                link = r.get("job_link")
                summ = r.get("job_summary", "")
                if link and summ:
                    summaries_by_link[link] = summ.strip()

    print(f"Loaded {len(skills_by_link)} skill link entries, {len(summaries_by_link)} summaries.")

    # 3. Process postings
    jobs = []
    reqs = []
    role_totals = Counter()
    role_skill_counts = Counter()
    skill_totals = Counter()

    print(f"Reading postings from {postings_csv.name}...")
    with open(postings_csv, newline="", encoding="utf-8", errors="ignore") as f:
        reader = csv.DictReader(f)
        for row in reader:
            link = row.get("job_link", "")
            title = pick(row, "job_title", "title").strip()
            company = pick(row, "company", "company_name").strip()
            location = pick(row, "job_location", "location").strip()
            level = pick(row, "job_level", "seniority").strip()
            desc = summaries_by_link.get(link, "")

            if not title:
                continue

            # Detect skills
            tag_skills = skills_by_link.get(link, set())
            detected = find(f"{title}\n{desc}\n{location}")
            # Also normalize tag_skills against taxonomy
            for s in tag_skills:
                norm_s = norm(s)
                # If s exists in taxonomy terms, add canonical name
                if s in skill_canonical_map:
                    detected.add(s)
                elif norm_s in skill_canonical_map:
                    detected.add(skill_canonical_map[norm_s])
                else:
                    # check with find
                    matched = find(s)
                    if matched:
                        detected |= matched

            role = classify_role(title)
            role_totals[role] += 1
            for sk in detected:
                role_skill_counts[(role, sk)] += 1
                skill_totals[sk] += 1

            if args.limit == 0 or len(jobs) < args.limit:
                jid = str(uuid.uuid4())
                final_desc = desc if len(desc) >= 50 else f"Job title: {title}. Company: {company}. Location: {location}. Seniority: {level}."
                years = infer_years(final_desc)
                sal = extract_salary(final_desc)
                jobs.append({
                    "id": jid,
                    "tenant_id": None,
                    "title": title[:200],
                    "company": company[:200] if company else "Unspecified",
                    "location": location[:200] if location else "Unspecified",
                    "seniority": level[:50] if level else "Mid-Level",
                    "years_required": years,
                    "salary_min": sal["min"] if sal else None,
                    "salary_max": sal["max"] if sal else None,
                    "salary_currency": sal["currency"] if sal else None,
                    "salary_period": sal["period"] if sal else None,
                    "salary_source": sal["source"] if sal else None,
                    "description": final_desc,
                    "source": "historical_csv",
                    "data_provenance": "historical",
                    "is_public": True,
                })

                # Add requirements
                for sk in sorted(detected):
                    c_id = skill_canonical_map.get(sk, norm(sk).replace(" ", "_"))
                    importance = "required" if skill_totals[sk] > 50 else "preferred"
                    reqs.append({
                        "id": str(uuid.uuid4()),
                        "job_id": jid,
                        "tenant_id": None,
                        "skill_name": sk[:100],
                        "canonical_id": c_id[:100],
                        "importance": importance,
                        "expected_level": 0.70,
                        "evidence_snippet": f"Identified in historical posting requirements for {title}",
                        "is_inferred": False,
                    })

    # 4. Derive market trends from real DB frequency only (no fabricated salaries/velocity/multipliers)
    trends = []
    centrality_map = taxonomy_service.compute_centrality_scores()
    print(f"Deriving market trends across roles...")
    for (role, sk), count in role_skill_counts.items():
        total_for_role = role_totals[role]
        if total_for_role == 0 or count < 3:
            continue

        freq = round(count / total_for_role, 4)
        cid = skill_canonical_map.get(sk, norm(sk).replace(" ", "_"))
        centrality = round(float(centrality_map.get(cid, 0.0)), 4)

        trends.append({
            "id": str(uuid.uuid4()),
            "skill_name": sk[:100],
            "target_role": role,
            "posting_frequency": freq,
            "centrality": centrality,
            "demand_velocity": 0.0,
            "salary_band": {},
            "forecast_quarters": [],
            "sample_size": count,
            "observation_count": 1,
            "data_provenance": "historical",
            "snapshot_id": "historical-snapshot",
        })

    print(f"Summary: Extracted {len(jobs)} jobs, {len(reqs)} requirements, {len(trends)} market trends across {len(role_totals)} role types.")

    if args.dry_run:
        print("Dry run completed. No database changes made.")
        return

    # 5. Insert into PostgreSQL
    print("Connecting to PostgreSQL with owner/ingest DATABASE_URL...")
    owner_url = os.environ.get("ALEMBIC_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not owner_url:
        raise RuntimeError(
            "Set DATABASE_URL (or ALEMBIC_DATABASE_URL) in environment before running import_jobs.py."
        )
    engine = create_engine(owner_url, pool_pre_ping=True)
    Session = sessionmaker(bind=engine)

    from app.models.models import Job, JobRequirement, MarketTrend

    now = datetime.now(timezone.utc)
    with Session() as db:
        print("Purging existing market feed jobs and market trends...")
        db.query(JobRequirement).filter(JobRequirement.tenant_id.is_(None)).delete()
        db.query(Job).filter(Job.source == "market_feed").delete()
        db.query(MarketTrend).delete()
        db.commit()

        print(f"Inserting {len(jobs)} jobs in batches...")
        for i in range(0, len(jobs), 1000):
            batch = [{**j, "created_at": now} for j in jobs[i:i + 1000]]
            db.bulk_insert_mappings(Job, batch)
        db.commit()

        print(f"Inserting {len(reqs)} job requirements in batches...")
        for i in range(0, len(reqs), 5000):
            batch = reqs[i:i + 5000]
            db.bulk_insert_mappings(JobRequirement, batch)
        db.commit()

        print(f"Inserting {len(trends)} market trends in batches...")
        for i in range(0, len(trends), 1000):
            batch = [{**t, "updated_at": now} for t in trends[i:i + 1000]]
            db.bulk_insert_mappings(MarketTrend, batch)
        db.commit()

    print("Ingestion complete. Real market datasets landed successfully into PostgreSQL 18.")


if __name__ == "__main__":
    main()
