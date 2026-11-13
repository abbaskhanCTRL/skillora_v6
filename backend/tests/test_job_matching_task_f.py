import asyncio
import uuid

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.ml.retrieval import hybrid_rrf, rank_documents_hybrid


def test_hybrid_rrf_formula_uses_k60():
    fused = hybrid_rrf(["d1", "d2", "d3"], ["d2", "d3", "d1"], k=60)
    scores = dict(fused)
    assert abs(scores["d2"] - (1 / 62 + 1 / 61)) < 1e-9
    assert abs(scores["d1"] - (1 / 61 + 1 / 63)) < 1e-9
    assert fused[0][0] == "d2"


def test_rank_documents_hybrid_ranks_relevant_job_first():
    docs = [
        {"id": "j1", "text": "Pastry Chef Baking Croissants", "canonical_ids": set()},
        {"id": "j2", "text": "Senior Python FastAPI Docker PostgreSQL Engineer", "canonical_ids": {"python", "fastapi", "docker", "postgresql"}},
    ]
    ranked, mode = rank_documents_hybrid("Python FastAPI Docker", docs, candidate_cids={"python", "fastapi", "docker"})
    assert ranked[0]["id"] == "j2"
    assert ranked[0]["retrieval_score"] > ranked[1]["retrieval_score"]
    assert mode in ("all-MiniLM-L6-v2", "deterministic_hash_degraded")


def test_jobs_api_filtering_dedup_no_fake_salary_and_tenant_isolation():
    async def _run():
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # Register two separate tenant users
            u1_email = f"jobmatch_a_{uuid.uuid4().hex[:8]}@skillora.ai"
            u2_email = f"jobmatch_b_{uuid.uuid4().hex[:8]}@skillora.ai"
            r1 = await client.post("/api/v1/auth/register", json={"email": u1_email, "password": "StrongPassword123!", "tenant_name": "OrgA"})
            r2 = await client.post("/api/v1/auth/register", json={"email": u2_email, "password": "StrongPassword123!", "tenant_name": "OrgB"})
            assert r1.status_code == 200 and r2.status_code == 200
            tok1 = r1.json()["data"]["access_token"]
            tok2 = r2.json()["data"]["access_token"]

            secret_title = f"SecretQuantumArchitect-{uuid.uuid4().hex[:6]}"
            p = await client.post(
                "/api/v1/jobs/paste",
                headers={"Authorization": f"Bearer {tok1}"},
                json={"title": secret_title, "company": "PrivateCo", "description": "Need Python and Docker experience.", "is_public": False},
            )
            assert p.status_code == 200
            priv_id = p.json()["data"]["id"]

            # Public/filtered list for tenant A includes private job; tenant B & anonymous must NOT see it
            list_a = await client.get(f"/api/v1/jobs?q={secret_title}", headers={"Authorization": f"Bearer {tok1}"})
            assert list_a.status_code == 200
            assert any(j["id"] == priv_id for j in list_a.json())

            list_b = await client.get(f"/api/v1/jobs?q={secret_title}", headers={"Authorization": f"Bearer {tok2}"})
            assert list_b.status_code == 200
            assert all(j["id"] != priv_id for j in list_b.json())

            # Public catalog listing: unique IDs, separated retrieval vs skill_match_pct, no fabricated salary/trend
            pub = await client.get("/api/v1/jobs?q=Python&limit=20")
            assert pub.status_code == 200
            items = pub.json()
            assert len(items) > 0
            assert len({j["id"] for j in items}) == len(items)
            for it in items:
                assert it["salary"] != "$135,000 - $165,000"
                assert it["trend"] != "+20% demand"
                assert "skill_match_pct" in it
                assert "retrieval_score" in it

    asyncio.run(_run())

