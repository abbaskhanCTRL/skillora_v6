from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.services.job_ingestion import (
    ArbeitnowFeedAdapter,
    LocalCsvJobAdapter,
    RemotiveFeedAdapter,
    compute_job_fingerprint,
    parse_explicit_salary_from_text,
    parse_explicit_years_required,
    persist_ingested_jobs,
)


def test_parsers_do_not_fabricate_missing_salary_or_years():
    assert parse_explicit_years_required("Looking for an awesome Python developer.") is None
    assert parse_explicit_years_required("Requires 5+ years of experience with Docker.") == 5.0

    smin, smax, scur, sper, ssrc = parse_explicit_salary_from_text("Competitive salary and great perks.")
    assert (smin, smax, scur, sper, ssrc) == (None, None, None, None, None)

    smin, smax, scur, sper, ssrc = parse_explicit_salary_from_text("Compensation: $140,000 - $170,000 per year.")
    assert (smin, smax, scur, sper, ssrc) == (140000.0, 170000.0, "USD", "year", "parsed_description")


def test_local_csv_adapter_skips_test_placeholders_and_dedups():
    rows = LocalCsvJobAdapter().fetch(limit=250)
    assert len(rows) > 100
    titles = {r.title for r in rows}
    assert "Public Staff Engineer" not in titles
    assert "Confidential Internal Role" not in titles
    assert all(r.data_provenance == "historical" for r in rows)


def test_remotive_and_arbeitnow_adapters_normalize_without_network():
    remotive_payload = {
        "jobs": [
            {
                "id": 9001,
                "title": "Backend Engineer",
                "company_name": "Acme Remote",
                "candidate_required_location": "Worldwide",
                "job_type": "full_time",
                "publication_date": "2026-10-01T12:00:00",
                "salary": "$110,000 - $130,000 per year",
                "url": "https://remotive.com/jobs/9001",
                "tags": ["Python", "Docker"],
                "description": "<p>Build services with Python, FastAPI, PostgreSQL. 3+ years of experience.</p>",
            }
        ]
    }
    mock_resp = MagicMock(status_code=200)
    mock_resp.json.return_value = remotive_payload
    mock_resp.raise_for_status.return_value = None

    with patch("app.services.job_ingestion.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.return_value = mock_resp
        items = RemotiveFeedAdapter().fetch(limit=10)
        assert len(items) == 1
        job = items[0]
        assert job.source == "remotive_public"
        assert job.data_provenance == "public_feed"
        assert job.external_id == "9001"
        assert job.salary_min == 110000.0
        assert job.salary_max == 130000.0
        assert job.salary_currency == "USD"
        assert job.salary_period == "year"
        assert job.years_required == 3.0

    # Rate limit (429) surfaces explicit error cleanly
    rate_resp = MagicMock(status_code=429)
    with patch("app.services.job_ingestion.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.return_value = rate_resp
        with pytest.raises(RuntimeError, match="429"):
            ArbeitnowFeedAdapter().fetch(limit=5)


def test_fingerprint_is_deterministic_across_whitespace_and_case():
    fp1 = compute_job_fingerprint("Senior Python  Engineer", "Acme Corp", "Build APIs with Python.")
    fp2 = compute_job_fingerprint("senior python engineer", " acme corp ", "build apis   with python.")
    assert fp1 == fp2

