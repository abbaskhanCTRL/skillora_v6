"""Load a public job-postings CSV (default: Kaggle 'LinkedIn Job Postings 2023-2024') into the DB
and derive monthly market trends. Postings are tagged source='market_feed' and tenant_id=NULL.

Expected files (names are matched loosely, check your download):
  data/raw/linkedin/postings.csv        (job_id, title, company_name, description, location, listed_time, ...)
  data/raw/linkedin/job_skills.csv      (job_id, skill_abr)          [optional]
  data/raw/linkedin/skills.csv          (skill_abr, skill_name)      [optional]

If the optional skill files are missing, skills are detected by matching the taxonomy
(skills.json from build_taxonomy.py) against the posting text.

LEGAL: scraped LinkedIn data may conflict with LinkedIn's terms. Use for private study/research,
do not redistribute, do not ship the raw file or the loaded DB. See docs/DATA_SOURCING_PLAN.md.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from common import RAW, TAXONOMY_DIR, first_existing, norm, pick


def build_matcher(taxonomy_path: Path):
    data = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    terms = {}
    for s in data["skills"]:
        # Skip 1-2 char aliases such as "py", "ts", "c": too many false positives in free text.
        for t in [s["name"], *s["aliases"]]:
            t = t.strip()
            if len(t) >= 3:
                terms.setdefault(norm(t), s["name"])
    # Longest-first alternation so "machine learning" wins over "learning".
    pattern = re.compile(
        r"(?<![A-Za-z0-9+#.])(" + "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True)) + r")(?![A-Za-z0-9+#])",
        re.IGNORECASE,
    )

    def find(text: str) -> set[str]:
        return {terms[norm(m)] for m in pattern.findall(text or "")}

    return find


def parse_month(raw: str) -> str | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    try:
        v = float(raw)
        if v > 1e11:  # milliseconds epoch
            v /= 1000.0
        return datetime.fromtimestamp(v, tz=timezone.utc).strftime("%Y-%m")
    except ValueError:
        pass
    try:
        return datetime.fromisoformat(raw[:19]).strftime("%Y-%m")
    except ValueError:
        return None


def salary_range(row) -> str | None:
    lo, hi = pick(row, "min_salary"), pick(row, "max_salary")
    if lo or hi:
        cur = pick(row, "currency") or ""
        per = pick(row, "pay_period") or ""
        return f"{cur} {lo}-{hi} {per}".strip()
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(RAW / "linkedin"))
    ap.add_argument("--taxonomy", default=str(TAXONOMY_DIR / "skills.json"))
    ap.add_argument("--limit", type=int, default=5000, help="max postings to load into the jobs table")
    ap.add_argument("--keyword", default="", help="only keep titles containing this (e.g. 'engineer')")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    d = Path(args.dir)
    postings = first_existing(d, "postings.csv", "job_postings.csv")
    find = build_matcher(Path(args.taxonomy))

    # Optional LinkedIn-provided skill tags
    tag_by_job: dict[str, set[str]] = defaultdict(set)
    skills_map = {}
    try:
        sp = first_existing(d, "skills.csv", "mappings/skills.csv")
        with open(sp, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                skills_map[pick(r, "skill_abr")] = pick(r, "skill_name")
        jp = first_existing(d, "job_skills.csv", "jobs/job_skills.csv")
        with open(jp, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                tag_by_job[pick(r, "job_id")].add(skills_map.get(pick(r, "skill_abr"), pick(r, "skill_abr")))
    except FileNotFoundError:
        pass

    jobs, reqs = [], []
    month_skill = Counter()
    month_total = Counter()
    kw = args.keyword.lower()

    with open(postings, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            title = pick(row, "title").strip()
            desc = pick(row, "description")
            if not title or len(desc) < 200:
                continue  # too thin to extract requirements from
            if kw and kw not in title.lower():
                continue
            detected = find(f"{title}\n{desc}\n{pick(row, 'skills_desc')}")
            detected |= {s for s in tag_by_job.get(pick(row, "job_id"), set()) if s}
            month = parse_month(pick(row, "listed_time", "original_listed_time", "first_seen"))
            if month:
                month_total[month] += 1
                for s in detected:
                    month_skill[(s, month)] += 1
            if len(jobs) < args.limit and detected:
                jid = str(uuid.uuid4())
                jobs.append(dict(
                    id=jid, tenant_id=None, title=title[:200], company=pick(row, "company_name", "company")[:200] or None,
                    location=pick(row, "location")[:100] or None, salary_range=salary_range(row),
                    description=desc, source="market_feed", is_active=True,
                ))
                for s in sorted(detected):
                    reqs.append(dict(id=str(uuid.uuid4()), job_id=jid, tenant_id=None, skill_name=s[:100],
                                     importance="required", expected_level=0.70, assumed_level=True))

    # Monthly frequency = share of postings that month mentioning the skill (0..1).
    trends = []
    by_skill = defaultdict(dict)
    for (s, m), n in month_skill.items():
        by_skill[s][m] = n / month_total[m]
    for s, series in by_skill.items():
        months = sorted(series)
        for i, m in enumerate(months):
            prev = series[months[i - 1]] if i else None
            growth = ((series[m] - prev) / prev) if prev else 0.0
            trends.append(dict(id=str(uuid.uuid4()), skill_name=s[:100], period=m,
                               posting_frequency=round(series[m], 6), growth_rate=round(growth, 4), is_forecast=0))

    print(f"jobs={len(jobs)} requirements={len(reqs)} trend_rows={len(trends)} months={len(month_total)}")
    if args.dry_run:
        return

    from app.core.database import Base, SyncSessionLocal, sync_engine
    import app.models  # noqa: F401  (registers all tables on Base)
    from app.models.job import Job, JobRequirement
    from app.models.skill import MarketTrend

    Base.metadata.create_all(bind=sync_engine)
    now = datetime.now(timezone.utc)
    with SyncSessionLocal() as db:
        db.query(JobRequirement).filter(JobRequirement.tenant_id.is_(None)).delete()
        db.query(Job).filter(Job.source == "market_feed").delete()
        db.query(MarketTrend).filter(MarketTrend.is_forecast == 0).delete()
        for chunk in range(0, len(jobs), 1000):
            db.bulk_insert_mappings(Job, [{**j, "created_at": now, "updated_at": now} for j in jobs[chunk:chunk + 1000]])
        for chunk in range(0, len(reqs), 5000):
            db.bulk_insert_mappings(JobRequirement, [{**r, "created_at": now, "updated_at": now} for r in reqs[chunk:chunk + 5000]])
        for chunk in range(0, len(trends), 5000):
            db.bulk_insert_mappings(MarketTrend, [{**t, "created_at": now, "updated_at": now} for t in trends[chunk:chunk + 5000]])
        db.commit()
    print("loaded.")


if __name__ == "__main__":
    main()
