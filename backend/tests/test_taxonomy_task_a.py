import asyncio
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.agents.agents import JobAgent
from app.agents.state import AnalysisState
from app.ml.extractor import extract_skills_with_evidence
from app.ml.normalizer import normalize_skill
from app.ml.taxonomy import (
    TaxonomyValidationError,
    taxonomy_service,
    validate_taxonomy_skills,
)


def test_taxonomy_integrity_no_cycles_collisions_or_duplicates():
    report = validate_taxonomy_skills(list(taxonomy_service.skills.values()))
    assert report["skill_count"] == 529
    assert report["unique_canonical_ids"] == 529
    assert report["cycles_detected"] == 0
    assert report["unresolved_references"] == 0
    assert report["alias_collisions"] == 0


def test_taxonomy_validation_rejects_prerequisite_cycle():
    bad = [
        {"name": "SkillA", "canonical_id": "a", "aliases": [], "prerequisites": ["SkillB"], "related": []},
        {"name": "SkillB", "canonical_id": "b", "aliases": [], "prerequisites": ["SkillA"], "related": []},
    ]
    with pytest.raises(TaxonomyValidationError, match="cycle"):
        validate_taxonomy_skills(bad)


def test_canonical_and_alias_normalization_precedence():
    assert normalize_skill("k8s").canonical_id == "kubernetes"
    assert normalize_skill("Postgres").canonical_id == "postgresql"
    assert normalize_skill("Large Language Models").canonical_id == normalize_skill("LLMs").canonical_id
    assert normalize_skill("Node.js").canonical_id == "nodejs"
    assert normalize_skill("Python").method == "exact"


def test_boundary_safe_extraction_symbols_and_no_substrings():
    resume_text = (
        "Experience:\n"
        "Built systems using C++, C#, .NET, and Node.js with PostgreSQL.\n"
        "Proficient in C and R programming languages.\n"
    )
    extracted = extract_skills_with_evidence(resume_text)
    cids = {s["canonical_id"] for s in extracted}
    assert "cpp" in cids
    assert "csharp" in cids
    assert "dotnetcore" in cids or normalize_skill(".NET").canonical_id in cids
    assert "nodejs" in cids
    assert "postgresql" in cids
    # Node.js must not trigger standalone JavaScript solely via '.js'
    assert "javascript" not in cids


def test_job_agent_and_extractor_do_not_fabricate_defaults():
    assert taxonomy_service.extract_job_requirements("Looking for a helpful teammate.") == []
    state = AnalysisState(job_description="Looking for a friendly teammate to welcome visitors.")
    result = asyncio.run(JobAgent().execute(state))
    assert result["job_requirements"] == []
    assert result.get("warnings")


def test_skills_api_returns_seeded_db_and_404_for_unknown():
    async def _run():
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/api/v1/skills?limit=600")
            assert resp.status_code == 200
            rows = resp.json()
            assert len(rows) == 529

            alias_resp = await client.get("/api/v1/skills/postgres")
            assert alias_resp.status_code == 200
            assert alias_resp.json()["canonical_id"] == "postgresql"

            missing_resp = await client.get("/api/v1/skills/not-a-real-skill-id-999")
            assert missing_resp.status_code == 404

    asyncio.run(_run())
