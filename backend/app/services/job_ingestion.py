from __future__ import annotations

import csv
import hashlib
import json
import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ml.taxonomy import taxonomy_service
from app.models.models import Job, JobRequirement

logger = logging.getLogger(__name__)

_TEST_PLACEHOLDER_PATTERNS = (
    "public description",
    "private jd text",
)


def compute_job_fingerprint(title: str, company: str, description: str) -> str:
    norm_title = re.sub(r"\s+", " ", (title or "").strip().lower())
    norm_company = re.sub(r"\s+", " ", (company or "").strip().lower())
    norm_desc = re.sub(r"\s+", " ", (description or "").strip().lower())[:500]
    raw = f"{norm_title}|{norm_company}|{norm_desc}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def parse_explicit_years_required(text: str) -> Optional[float]:
    if not text:
        return None
    m = re.search(
        r"\b(\d{1,2})(?:\s*\+|\s*-\s*\d{1,2})?\s+years?\s+(?:of\s+)?experience\b",
        text,
        re.I,
    )
    if m:
        years = float(m.group(1))
        if 0 <= years <= 30:
            return years
    m2 = re.search(r"experience\s+required:\s*(\d{1,2})\+?\s+years?", text, re.I)
    if m2:
        years = float(m2.group(1))
        if 0 <= years <= 30:
            return years
    return None


def parse_explicit_salary_from_text(text: str) -> Tuple[Optional[float], Optional[float], Optional[str], Optional[str], Optional[str]]:
    """
    Extracts salary ONLY when explicitly stated with currency symbols/units. Never fabricates salary estimates.
    """
    if not text:
        return None, None, None, None, None
    m = re.search(
        r"(\$|USD|EUR|GBP)\s*([\d,]{2,7})(?:k)?\s*(?:-|to|–)\s*(?:\$|USD|EUR|GBP)?\s*([\d,]{2,7})(?:k)?\s*(?:per\s+(year|annum|month|hour)|/\s*(yr|year|mo|month|hr|hour))?",
        text,
        re.I,
    )
    if not m:
        return None, None, None, None, None
    sym = m.group(1).upper()
    currency = {"USD": "USD", "$": "USD", "EUR": "EUR", "GBP": "GBP"}.get(sym, sym)
    raw_min = float(m.group(2).replace(",", ""))
    raw_max = float(m.group(3).replace(",", ""))
    chunk = m.group(0).lower()
    if "k" in chunk and raw_max < 1000:
        raw_min *= 1000.0
        raw_max *= 1000.0
    unit = (m.group(4) or m.group(5) or "year").lower()
    period = {
        "yr": "year",
        "annum": "year",
        "year": "year",
        "mo": "month",
        "month": "month",
        "hr": "hour",
        "hour": "hour",
    }.get(unit, "year")
    if raw_min > raw_max:
        raw_min, raw_max = raw_max, raw_min
    return raw_min, raw_max, currency, period, "parsed_description"


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    cleaned = re.sub(r"<[^>]+>", " ", raw)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def _parse_iso_dt(value: Any) -> Optional[datetime]:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)) and value > 0:
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        except Exception:
            return None
    if isinstance(value, str) and value.strip():
        txt = value.strip().replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(txt)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            return None
    return None


@dataclass
class NormalizedJobPayload:
    title: str
    company: str
    description: str
    source: str
    data_provenance: str
    employer_name: Optional[str] = None
    location: str = "Remote"
    country: Optional[str] = None
    seniority: str = "Mid-Level"
    employment_type: Optional[str] = None
    years_required: Optional[float] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    salary_period: Optional[str] = None
    salary_source: Optional[str] = None
    url: Optional[str] = None
    external_id: Optional[str] = None
    posted_at: Optional[datetime] = None
    is_public: bool = True
    is_active: bool = True
    explicit_requirements: List[Dict[str, Any]] = field(default_factory=list)
    ingestion_metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        return compute_job_fingerprint(self.title, self.company, self.description)


def _normalize_requirements(payload: NormalizedJobPayload) -> List[Dict[str, Any]]:
    by_cid: Dict[str, Dict[str, Any]] = {}
    for req in taxonomy_service.extract_job_requirements(payload.description):
        by_cid[req["canonical_id"]] = {
            "skill_name": req["skill_name"][:100],
            "canonical_id": req["canonical_id"][:100],
            "importance": req.get("importance", "required"),
            "expected_level": float(req.get("expected_level", 0.70)),
            "evidence_snippet": req.get("evidence_snippet"),
            "is_inferred": False,
        }

    for item in payload.explicit_requirements:
        raw_name = str(item.get("canonical_id") or item.get("skill_name") or item.get("name") or "").strip()
        if not raw_name:
            continue
        norm = taxonomy_service.normalize_skill(raw_name)
        if not norm:
            continue
        cid, canon_name, _method = norm
        if cid not in by_cid:
            by_cid[cid] = {
                "skill_name": canon_name[:100],
                "canonical_id": cid[:100],
                "importance": str(item.get("importance") or "required"),
                "expected_level": float(item.get("expected_level") or 0.70),
                "evidence_snippet": item.get("evidence_snippet") or f"Structured requirement from {payload.source}",
                "is_inferred": False,
            }
    return list(by_cid.values())


class LocalCsvJobAdapter:
    """Reads persisted historical jobs CSV cleanly while excluding short test placeholders."""

    source_name = "local_historical_csv"

    def __init__(self, csv_path: Optional[Path] = None):
        default_path = Path(__file__).resolve().parents[2] / "data" / "processed" / "jobs_sample.csv"
        self.csv_path = csv_path or default_path

    def fetch(self, limit: Optional[int] = None) -> List[NormalizedJobPayload]:
        if not self.csv_path.exists():
            raise FileNotFoundError(f"Local CSV dataset not found: {self.csv_path}")
        results: List[NormalizedJobPayload] = []
        seen_fp: Set[str] = set()
        with self.csv_path.open("r", newline="", encoding="utf-8", errors="ignore") as f:
            for row in csv.DictReader(f):
                title = (row.get("title") or row.get("job_title") or "").strip()
                desc = (row.get("description") or row.get("job_summary") or "").strip()
                company = (row.get("company") or row.get("company_name") or "Historical Dataset Listing").strip()
                if not title or not desc or len(desc) < 40:
                    continue
                if desc.lower() in _TEST_PLACEHOLDER_PATTERNS:
                    continue
                if title in {"Public Staff Engineer", "Confidential Internal Role"}:
                    continue
                ext_id = (row.get("job_id") or row.get("id") or "").strip() or None
                yrs = parse_explicit_years_required(desc)
                smin, smax, scur, sper, ssrc = parse_explicit_salary_from_text(desc)
                fp = compute_job_fingerprint(title, company, desc)
                if fp in seen_fp:
                    continue
                seen_fp.add(fp)
                results.append(
                    NormalizedJobPayload(
                        title=title[:200],
                        company=company[:200],
                        employer_name=None if company == "Historical Dataset Listing" else company[:200],
                        location=(row.get("location") or "Unspecified")[:200],
                        seniority=(row.get("seniority") or "Mid-Level")[:50],
                        years_required=yrs,
                        salary_min=smin,
                        salary_max=smax,
                        salary_currency=scur,
                        salary_period=sper,
                        salary_source=ssrc,
                        external_id=ext_id[:160] if ext_id else None,
                        description=desc,
                        source=self.source_name,
                        data_provenance="historical",
                        is_public=True,
                        ingestion_metadata={"file": self.csv_path.name},
                    )
                )
                if limit and len(results) >= limit:
                    break
        return results


class LocalSampleJsonAdapter:
    """Loads persisted sample_jobs.json while faithfully marking synthetic vs historical provenance."""

    source_name = "local_sample_json"

    def __init__(self, json_path: Optional[Path] = None):
        default_path = Path(__file__).resolve().parents[2] / "data" / "samples" / "sample_jobs.json"
        self.json_path = json_path or default_path

    def fetch(self, limit: Optional[int] = None) -> List[NormalizedJobPayload]:
        if not self.json_path.exists():
            raise FileNotFoundError(f"Sample jobs JSON not found: {self.json_path}")
        raw = json.loads(self.json_path.read_text(encoding="utf-8"))
        results: List[NormalizedJobPayload] = []
        seen_fp: Set[str] = set()
        for row in raw:
            title = str(row.get("title") or "").strip()
            company = str(row.get("company") or "Unknown Employer").strip()
            desc = str(row.get("description") or "").strip()
            if not title or not desc:
                continue
            fp = compute_job_fingerprint(title, company, desc)
            if fp in seen_fp:
                continue
            seen_fp.add(fp)
            is_syn = bool(row.get("is_synthetic", False))
            yrs = row.get("years_required")
            if yrs is None:
                yrs = parse_explicit_years_required(desc)
            else:
                yrs = float(yrs)
            results.append(
                NormalizedJobPayload(
                    title=title[:200],
                    company=company[:200],
                    employer_name=company[:200],
                    location=str(row.get("location") or "Remote")[:200],
                    seniority=str(row.get("seniority") or "Mid-Level")[:50],
                    years_required=yrs,
                    external_id=str(row.get("id"))[:160] if row.get("id") else None,
                    description=desc,
                    source=self.source_name,
                    data_provenance="synthetic" if is_syn else "historical",
                    is_public=True,
                    explicit_requirements=list(row.get("requirements") or []),
                    ingestion_metadata={
                        "file": self.json_path.name,
                        "label_source": row.get("label_source"),
                        "is_synthetic": is_syn,
                    },
                )
            )
            if limit and len(results) >= limit:
                break
        return results


class RemotiveFeedAdapter:
    """Free, unauthenticated public Remotive remote jobs API adapter."""

    source_name = "remotive_public"
    endpoint = "https://remotive.com/api/remote-jobs"

    def __init__(self, category: str = "software-dev", timeout: float = 12.0):
        self.category = category
        self.timeout = timeout

    def fetch(self, limit: int = 50) -> List[NormalizedJobPayload]:
        params = {"limit": limit}
        if self.category:
            params["category"] = self.category
        with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
            resp = client.get(self.endpoint, params=params)
            if resp.status_code == 429:
                raise RuntimeError("Remotive public feed rate-limited request (HTTP 429).")
            resp.raise_for_status()
            data = resp.json()
        jobs = data.get("jobs") or []
        out: List[NormalizedJobPayload] = []
        for item in jobs[:limit]:
            desc = _strip_html(str(item.get("description") or ""))
            if not desc:
                continue
            title = str(item.get("title") or "").strip()
            company = str(item.get("company_name") or "Remotive Employer").strip()
            smin, smax, scur, sper, ssrc = parse_explicit_salary_from_text(str(item.get("salary") or "") or desc)
            out.append(
                NormalizedJobPayload(
                    title=title[:200],
                    company=company[:200],
                    employer_name=company[:200],
                    location=str(item.get("candidate_required_location") or "Remote")[:200],
                    employment_type=str(item.get("job_type") or "")[:60] or None,
                    years_required=parse_explicit_years_required(desc),
                    salary_min=smin,
                    salary_max=smax,
                    salary_currency=scur,
                    salary_period=sper,
                    salary_source=ssrc,
                    url=str(item.get("url") or "")[:1024] or None,
                    external_id=str(item.get("id"))[:160] if item.get("id") is not None else None,
                    posted_at=_parse_iso_dt(item.get("publication_date")),
                    description=desc,
                    source=self.source_name,
                    data_provenance="public_feed",
                    is_public=True,
                    explicit_requirements=[{"name": tag, "importance": "preferred", "expected_level": 0.6} for tag in (item.get("tags") or [])],
                    ingestion_metadata={"category": item.get("category"), "feed": "remotive"},
                )
            )
        return out


class ArbeitnowFeedAdapter:
    """Free, unauthenticated public Arbeitnow job board API adapter."""

    source_name = "arbeitnow_public"
    endpoint = "https://www.arbeitnow.com/api/job-board-api"

    def __init__(self, timeout: float = 12.0):
        self.timeout = timeout

    def fetch(self, limit: int = 50) -> List[NormalizedJobPayload]:
        with httpx.Client(timeout=self.timeout, follow_redirects=True) as client:
            resp = client.get(self.endpoint)
            if resp.status_code == 429:
                raise RuntimeError("Arbeitnow public feed rate-limited request (HTTP 429).")
            resp.raise_for_status()
            data = resp.json()
        rows = data.get("data") or []
        out: List[NormalizedJobPayload] = []
        for item in rows[:limit]:
            desc = _strip_html(str(item.get("description") or ""))
            if not desc:
                continue
            title = str(item.get("title") or "").strip()
            company = str(item.get("company_name") or "Arbeitnow Employer").strip()
            smin, smax, scur, sper, ssrc = parse_explicit_salary_from_text(desc)
            out.append(
                NormalizedJobPayload(
                    title=title[:200],
                    company=company[:200],
                    employer_name=company[:200],
                    location=str(item.get("location") or ("Remote" if item.get("remote") else "Unspecified"))[:200],
                    employment_type=", ".join(item.get("job_types") or [])[:60] or None,
                    years_required=parse_explicit_years_required(desc),
                    salary_min=smin,
                    salary_max=smax,
                    salary_currency=scur,
                    salary_period=sper,
                    salary_source=ssrc,
                    url=str(item.get("url") or "")[:1024] or None,
                    external_id=str(item.get("slug"))[:160] if item.get("slug") else None,
                    posted_at=_parse_iso_dt(item.get("created_at")),
                    description=desc,
                    source=self.source_name,
                    data_provenance="public_feed",
                    is_public=True,
                    explicit_requirements=[{"name": tag, "importance": "preferred", "expected_level": 0.6} for tag in (item.get("tags") or [])],
                    ingestion_metadata={"remote": item.get("remote"), "feed": "arbeitnow"},
                )
            )
        return out


def persist_ingested_jobs(db: Session, payloads: Sequence[NormalizedJobPayload]) -> Dict[str, Any]:
    """
    Idempotently inserts/updates normalized public job payloads and their taxonomy-linked requirements.
    Deduplicates via (source, external_id) and normalized public fingerprint without creating duplicates.
    """
    now = datetime.now(timezone.utc)
    inserted = 0
    updated = 0
    skipped_duplicates = 0
    reqs_created = 0

    # Preload existing public lookup maps for fast idempotency
    existing_jobs = db.execute(select(Job).where(Job.tenant_id.is_(None))).scalars().all()
    by_src_ext: Dict[Tuple[str, str], Job] = {
        (j.source, j.external_id): j for j in existing_jobs if j.external_id
    }
    by_fp: Dict[str, Job] = {j.fingerprint: j for j in existing_jobs if j.fingerprint}

    batch_fps: Set[str] = set()
    batch_src_ext: Set[Tuple[str, str]] = set()

    for payload in payloads:
        fp = payload.fingerprint
        src_ext_key = (payload.source, payload.external_id) if payload.external_id else None

        if src_ext_key and src_ext_key in batch_src_ext:
            skipped_duplicates += 1
            continue
        if fp in batch_fps:
            skipped_duplicates += 1
            continue

        existing = None
        if src_ext_key and src_ext_key in by_src_ext:
            existing = by_src_ext[src_ext_key]
        elif fp in by_fp:
            existing = by_fp[fp]

        if existing is not None:
            existing.last_verified_at = now
            existing.fetched_at = existing.fetched_at or now
            existing.is_active = payload.is_active
            if payload.url and not existing.url:
                existing.url = payload.url
            if payload.salary_min is not None and existing.salary_min is None:
                existing.salary_min = payload.salary_min
                existing.salary_max = payload.salary_max
                existing.salary_currency = payload.salary_currency
                existing.salary_period = payload.salary_period
                existing.salary_source = payload.salary_source
            updated += 1
            if src_ext_key:
                batch_src_ext.add(src_ext_key)
            batch_fps.add(fp)
            continue

        norm_reqs = _normalize_requirements(payload)
        emb_text = f"{payload.title} {payload.company or ''} {' '.join(r['skill_name'] for r in norm_reqs)} {(payload.description or '')[:500]}"
        from app.ml.embeddings import get_text_embedding

        job = Job(
            id=str(uuid.uuid4()),
            tenant_id=None,
            title=payload.title[:200],
            company=payload.company[:200],
            employer_name=payload.employer_name,
            location=payload.location[:200],
            country=payload.country,
            seniority=payload.seniority[:50],
            employment_type=payload.employment_type,
            years_required=payload.years_required,
            salary_min=payload.salary_min,
            salary_max=payload.salary_max,
            salary_currency=payload.salary_currency,
            salary_period=payload.salary_period,
            salary_source=payload.salary_source,
            url=payload.url,
            external_id=payload.external_id,
            fingerprint=fp,
            description=payload.description,
            source=payload.source,
            data_provenance=payload.data_provenance,
            ingestion_metadata=payload.ingestion_metadata,
            is_public=True,
            is_active=payload.is_active,
            posted_at=payload.posted_at,
            fetched_at=now,
            last_verified_at=now,
            embedding=get_text_embedding(emb_text),
            created_at=now,
        )
        db.add(job)
        db.flush()

        for req_item in norm_reqs:
            db.add(
                JobRequirement(
                    id=str(uuid.uuid4()),
                    job_id=job.id,
                    tenant_id=None,
                    skill_name=req_item["skill_name"],
                    canonical_id=req_item["canonical_id"],
                    importance=req_item["importance"],
                    expected_level=req_item["expected_level"],
                    evidence_snippet=req_item["evidence_snippet"],
                    is_inferred=req_item["is_inferred"],
                )
            )
            reqs_created += 1

        inserted += 1
        by_fp[fp] = job
        batch_fps.add(fp)
        if src_ext_key:
            by_src_ext[src_ext_key] = job
            batch_src_ext.add(src_ext_key)

    db.commit()
    return {
        "input_count": len(payloads),
        "inserted": inserted,
        "updated": updated,
        "skipped_duplicates": skipped_duplicates,
        "requirements_created": reqs_created,
    }

