"""
E14: Phase 7 Institutional Career Intelligence, Multi-Tenant Workspaces, and Workforce Analytics Evaluation.
Evaluates:
1. Multi-tenant organizational isolation (zero cross-tenant visibility)
2. Granular candidate consent enforcement (unconsented 403, scoped views, instant revocation)
3. Privacy-preserving cohort skill intelligence (< 5 small-cell suppression)
4. Career Advisor workspace & AES-256 encrypted notes (storage ciphertext verification & student privacy boundary)
5. Curriculum intelligence & Curriculum-to-Market Gap Analyzer against real database jobs
6. Institutional roadmap templates & personalized candidate gap adoption
7. Consented placement outcome analytics (n >= 30 cohort protection threshold)
8. Multi-format institutional report exports (JSON & RFC-4180 CSV generation)

Outputs: eval/results/phase7_eval.json
"""
from __future__ import annotations

import asyncio
import io
import json
import sys
import time
import uuid
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from app.main import app
from app.core.database import AsyncSessionLocal
from app.models.models import (
    Organization,
    OrganizationMembership,
    AdvisorNote,
    CareerOutcome,
    Job,
    JobRequirement,
    generate_uuid,
)


async def _create_user(client: AsyncClient, prefix: str) -> dict:
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@eval.institution.edu"
    pwd = "EvalSecurePass!2026"
    resp = await client.post("/api/v1/auth/register", json={"email": email, "password": pwd})
    assert resp.status_code == 200, f"Registration failed: {resp.text}"
    data = resp.json()["data"]
    return {
        "token": data["access_token"],
        "user_id": data["user"]["id"],
        "tenant_id": data["user"]["tenant_id"],
        "email": email,
    }


async def run_eval() -> None:
    results_dir = BASE_DIR / "eval" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    metrics: dict = {}
    details: dict = {}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # ----------------------------------------------------
        # 1. Multi-Tenant Organizational Isolation
        # ----------------------------------------------------
        owner_a = await _create_user(client, "eval_owner_a")
        owner_b = await _create_user(client, "eval_owner_b")

        org_a_resp = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {owner_a['token']}"},
            json={"name": "Eval State University", "org_type": "university"}
        )
        assert org_a_resp.status_code in [200, 201]
        org_a_id = org_a_resp.json()["data"]["id"]

        org_b_resp = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {owner_b['token']}"},
            json={"name": "Eval Technical Institute", "org_type": "college"}
        )
        assert org_b_resp.status_code in [200, 201]
        org_b_id = org_b_resp.json()["data"]["id"]

        dept_a = await client.post(
            f"/api/v1/institutions/{org_a_id}/departments",
            headers={"Authorization": f"Bearer {owner_a['token']}"},
            json={"name": "Computer Science", "code": "CS"}
        )
        assert dept_a.status_code in [200, 201]
        dept_a_id = dept_a.json()["data"]["id"]

        # Owner B attempts to access Org A department -> 403 Forbidden
        b_access_a = await client.get(
            f"/api/v1/institutions/{org_a_id}/departments",
            headers={"Authorization": f"Bearer {owner_b['token']}"}
        )
        metrics["multi_tenant_cross_org_isolation_enforced"] = (b_access_a.status_code == 403)
        details["cross_org_status_code"] = b_access_a.status_code

        # ----------------------------------------------------
        # 2. Granular Candidate Consent Sharing & Revocation
        # ----------------------------------------------------
        student = await _create_user(client, "eval_student_share")
        stranger = await _create_user(client, "eval_student_unconsented")

        # Unconsented student access -> 403
        unconsented_view = await client.get(
            f"/api/v1/institutions/{org_a_id}/advisor/students/{stranger['user_id']}/profile",
            headers={"Authorization": f"Bearer {owner_a['token']}"}
        )
        metrics["unconsented_student_access_rejected"] = (unconsented_view.status_code == 403)

        # Grant consent with scope ["skills"]
        grant_resp = await client.post(
            "/api/v1/institutions/shares",
            headers={"Authorization": f"Bearer {student['token']}"},
            json={"organization_id": org_a_id, "share_scopes": ["skills"], "expires_days": 14}
        )
        assert grant_resp.status_code in [200, 201]
        share_id = grant_resp.json()["data"]["id"]

        consented_view = await client.get(
            f"/api/v1/institutions/{org_a_id}/advisor/students/{student['user_id']}/profile",
            headers={"Authorization": f"Bearer {owner_a['token']}"}
        )
        prof_data = consented_view.json()["data"]
        metrics["consented_profile_access_granted"] = (consented_view.status_code == 200)
        metrics["consented_scope_restricted_to_granted_categories"] = (
            "skills" in prof_data["shared_scopes"] and "profile" not in prof_data["shared_scopes"]
        )

        # Revoke consent
        rev_resp = await client.post(
            f"/api/v1/institutions/shares/{share_id}/revoke",
            headers={"Authorization": f"Bearer {student['token']}"}
        )
        assert rev_resp.status_code == 200

        view_after_rev = await client.get(
            f"/api/v1/institutions/{org_a_id}/advisor/students/{student['user_id']}/profile",
            headers={"Authorization": f"Bearer {owner_a['token']}"}
        )
        metrics["revoked_consent_immediately_blocks_access"] = (view_after_rev.status_code == 403)

        # ----------------------------------------------------
        # 3. Privacy-Preserving Cohort Skill Intelligence (< 5 suppression)
        # ----------------------------------------------------
        prog_resp = await client.post(
            f"/api/v1/institutions/{org_a_id}/programs",
            headers={"Authorization": f"Bearer {owner_a['token']}"},
            json={"department_id": dept_a_id, "name": "B.S. in Computer Science", "code": "CS-BS"}
        )
        prog_id = prog_resp.json()["data"]["id"]

        small_cohort = await client.post(
            f"/api/v1/institutions/{org_a_id}/cohorts",
            headers={"Authorization": f"Bearer {owner_a['token']}"},
            json={"program_id": prog_id, "name": "Small Pilot Cohort 2026", "enrollment_year": 2022}
        )
        small_cohort_id = small_cohort.json()["data"]["id"]

        # Only 2 students onboarded (below suppression threshold of 5)
        stu1 = await _create_user(client, "pilot_s1")
        stu2 = await _create_user(client, "pilot_s2")
        await client.post(f"/api/v1/institutions/{org_a_id}/cohorts/{small_cohort_id}/students", headers={"Authorization": f"Bearer {owner_a['token']}"}, json={"user_id": stu1["user_id"]})
        await client.post(f"/api/v1/institutions/{org_a_id}/cohorts/{small_cohort_id}/students", headers={"Authorization": f"Bearer {owner_a['token']}"}, json={"user_id": stu2["user_id"]})
        await client.post("/api/v1/institutions/shares", headers={"Authorization": f"Bearer {stu1['token']}"}, json={"organization_id": org_a_id, "share_scopes": ["skills"]})
        await client.post("/api/v1/institutions/shares", headers={"Authorization": f"Bearer {stu2['token']}"}, json={"organization_id": org_a_id, "share_scopes": ["skills"]})

        small_agg = await client.get(
            f"/api/v1/institutions/{org_a_id}/cohorts/{small_cohort_id}/skills/aggregate",
            headers={"Authorization": f"Bearer {owner_a['token']}"}
        )
        small_data = small_agg.json()["data"]
        metrics["small_cell_cohort_skill_suppression_active"] = (
            small_data.get("privacy_suppression") is True
            and small_data.get("consented_students_count", 0) < 5
            and len(small_data.get("skills", [])) == 0
        )
        details["small_cohort_privacy_note"] = small_data.get("privacy_note")

        # ----------------------------------------------------
        # 4. Career Advisor Workspace & AES-256 Encrypted Notes
        # ----------------------------------------------------
        adv_student = await _create_user(client, "adv_target_stu")
        await client.post("/api/v1/institutions/shares", headers={"Authorization": f"Bearer {adv_student['token']}"}, json={"organization_id": org_a_id, "share_scopes": ["profile", "skills"]})

        secret_guidance = f"Confidential recommendation: student is transitioning to Distributed Systems. Token-{uuid.uuid4().hex}"
        note_resp = await client.post(
            f"/api/v1/institutions/{org_a_id}/advisor/students/{adv_student['user_id']}/notes",
            headers={"Authorization": f"Bearer {owner_a['token']}"},
            json={"note_text": secret_guidance, "is_shared_with_student": False}
        )
        assert note_resp.status_code in [200, 201]
        note_id = note_resp.json()["data"]["id"]

        # Verify DB storage is AES-256 encrypted (does not contain plaintext)
        async with AsyncSessionLocal() as db:
            org_row = (await db.execute(select(Organization).where(Organization.id == org_a_id))).scalars().first()
            await db.execute(text(f"SELECT set_config('app.current_tenant', '{org_row.tenant_id}', false)"))
            # Raw SQL bypasses ORM type decorators: verifies ciphertext in PostgreSQL storage
            raw_res = await db.execute(text("SELECT note_text FROM advisor_notes WHERE id = :id"), {"id": note_id})
            raw_ciphertext = raw_res.scalar()
            metrics["advisor_note_aes256_ciphertext_in_storage"] = (
                raw_ciphertext is not None and raw_ciphertext != secret_guidance and len(raw_ciphertext) > 64
            )

            # ORM transparently decrypts on read
            raw_note = (await db.execute(select(AdvisorNote).where(AdvisorNote.id == note_id))).scalars().first()
            raw_stored_text = raw_note.note_text
            metrics["advisor_note_transparent_decryption_on_read"] = (raw_stored_text == secret_guidance)

        # Advisor fetches notes via API -> transparently decrypted
        advisor_notes_view = await client.get(
            f"/api/v1/institutions/{org_a_id}/advisor/students/{adv_student['user_id']}/notes",
            headers={"Authorization": f"Bearer {owner_a['token']}"}
        )
        assert advisor_notes_view.status_code == 200
        adv_notes_data = advisor_notes_view.json()["data"]
        metrics["advisor_workspace_notes_api_decrypted"] = (
            len(adv_notes_data) >= 1 and adv_notes_data[0]["note_text"] == secret_guidance
        )

        # Non-member/unauthorized user cannot read advisor notes -> 403 Forbidden
        unauth_notes_view = await client.get(
            f"/api/v1/institutions/{org_a_id}/advisor/students/{adv_student['user_id']}/notes",
            headers={"Authorization": f"Bearer {owner_b['token']}"}
        )
        metrics["unauthorized_user_blocked_from_advisor_notes"] = (unauth_notes_view.status_code == 403)

        # ----------------------------------------------------
        # 5. Curriculum Intelligence & Market Gap Analyzer
        # ----------------------------------------------------
        course_resp = await client.post(
            f"/api/v1/institutions/{org_a_id}/programs/{prog_id}/courses",
            headers={"Authorization": f"Bearer {owner_a['token']}"},
            json={
                "course_code": "CS-401",
                "course_name": "Cloud Computing and Distributed Systems",
                "credits": 4.0,
                "description": "Foundations of cloud systems using Python, Docker, and PostgreSQL databases."
            }
        )
        course_id = course_resp.json()["data"]["id"]

        # AI extraction
        ai_ext = await client.post(
            f"/api/v1/institutions/{org_a_id}/courses/{course_id}/extract-skills",
            headers={"Authorization": f"Bearer {owner_a['token']}"},
            json={"syllabus_text": "Syllabus covers Python programming, Docker virtualization, and PostgreSQL relational schemas."}
        )
        assert ai_ext.status_code == 200
        extracted_skills = ai_ext.json()["data"]
        metrics["curriculum_ai_skill_extraction_count"] = len(extracted_skills)
        metrics["curriculum_ai_skill_extraction_functional"] = len(extracted_skills) >= 2

        # Approve extraction
        for m in extracted_skills:
            await client.post(
                f"/api/v1/institutions/{org_a_id}/courses/{course_id}/mappings/{m['id']}/review",
                headers={"Authorization": f"Bearer {owner_a['token']}"},
                json={"review_status": "approved"}
            )

        # Market Gap benchmark with a dedicated cloud infrastructure role
        unique_role = f"Specialist Cloud Architect {uuid.uuid4().hex[:6]}"
        async with AsyncSessionLocal() as db:
            org_row = (await db.execute(select(Organization).where(Organization.id == org_a_id))).scalars().first()
            org_tenant_id = org_row.tenant_id
            await db.execute(text(f"SELECT set_config('app.current_tenant', '{org_tenant_id}', false)"))

            eval_job = Job(
                id=generate_uuid(),
                tenant_id=org_tenant_id,
                title=unique_role,
                company="Apex Distributed Systems",
                location="Remote",
                description="Looking for Python, Kubernetes, Terraform, and Prometheus.",
                is_active=True,
            )
            db.add(eval_job)
            await db.flush()

            db.add_all([
                JobRequirement(id=generate_uuid(), tenant_id=org_tenant_id, job_id=eval_job.id, skill_name="Python", canonical_id="python", importance="required"),
                JobRequirement(id=generate_uuid(), tenant_id=org_tenant_id, job_id=eval_job.id, skill_name="Kubernetes", canonical_id="kubernetes", importance="required"),
                JobRequirement(id=generate_uuid(), tenant_id=org_tenant_id, job_id=eval_job.id, skill_name="Terraform", canonical_id="terraform", importance="required"),
            ])
            await db.commit()

        gap_eval = await client.post(
            f"/api/v1/institutions/{org_a_id}/programs/{prog_id}/market-gap",
            headers={"Authorization": f"Bearer {owner_a['token']}"},
            json={"target_role": unique_role, "min_jobs_sample": 1}
        )
        assert gap_eval.status_code == 200
        gap_res = gap_eval.json()["data"]
        critical_skills = [g["canonical_skill_id"] for g in gap_res.get("critical_gaps", [])]
        metrics["curriculum_to_market_gap_detection_accurate"] = (
            "kubernetes" in critical_skills and "terraform" in critical_skills
        )
        metrics["market_alignment_pct_reported"] = gap_res.get("market_alignment_score")

        # ----------------------------------------------------
        # 6. Institutional Roadmap Templates & Candidate Adoption
        # ----------------------------------------------------
        tpl_resp = await client.post(
            f"/api/v1/institutions/{org_a_id}/roadmaps/templates",
            headers={"Authorization": f"Bearer {owner_a['token']}"},
            json={
                "title": "Cloud SRE Mastery Template",
                "target_role": "Site Reliability Engineer",
                "target_skill_clusters": ["python", "kubernetes", "docker", "terraform"],
                "milestone_weeks": 16,
                "is_published": True,
            }
        )
        tpl_id = tpl_resp.json()["data"]["id"]

        adopt_resp = await client.post(
            f"/api/v1/institutions/{org_a_id}/roadmaps/templates/{tpl_id}/adopt",
            headers={"Authorization": f"Bearer {student['token']}"}
        )
        adopt_data = adopt_resp.json()["data"]
        metrics["roadmap_template_personalized_adoption_functional"] = (
            adopt_resp.status_code == 200 and adopt_data.get("created_items_count", 0) >= 3
        )

        # ----------------------------------------------------
        # 7. Placement Outcomes Cohort Protection (n >= 30)
        # ----------------------------------------------------
        # With < 30 outcomes, analytics MUST enforce privacy protection
        small_outcomes = await client.get(
            f"/api/v1/institutions/{org_a_id}/outcomes/analytics",
            headers={"Authorization": f"Bearer {owner_a['token']}"}
        )
        small_outc_data = small_outcomes.json()["data"]
        metrics["placement_outcomes_n_ge_30_protection_active"] = (
            small_outc_data.get("privacy_suppression") is True
            and small_outc_data.get("reason") == "SAMPLE_SIZE_BELOW_THRESHOLD"
            and small_outc_data.get("minimum_required_cohort_size") == 30
        )

        # ----------------------------------------------------
        # 8. Institutional Report Exports (JSON & CSV)
        # ----------------------------------------------------
        json_rep = await client.get(
            f"/api/v1/institutions/{org_a_id}/reports/curriculum_gap?program_id={prog_id}&format=json",
            headers={"Authorization": f"Bearer {owner_a['token']}"}
        )
        metrics["institutional_report_json_export_valid"] = (
            json_rep.status_code == 200 and "application/json" in json_rep.headers.get("content-type", "")
        )

        csv_rep = await client.get(
            f"/api/v1/institutions/{org_a_id}/reports/curriculum_gap?program_id={prog_id}&format=csv",
            headers={"Authorization": f"Bearer {owner_a['token']}"}
        )
        csv_text = csv_rep.text
        metrics["institutional_report_csv_export_valid"] = (
            csv_rep.status_code == 200 and "text/csv" in csv_rep.headers.get("content-type", "") and "critical_gaps_count" in csv_text
        )

    duration = round(time.perf_counter() - t0, 3)

    # Invariant evaluation: all metrics must be True or valid
    passed_invariants = all(v is True for k, v in metrics.items() if isinstance(v, bool))

    eval_result = {
        "evaluation_name": "E14_Institutional_Career_Intelligence_And_Workforce_Analytics",
        "evaluated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "duration_seconds": duration,
        "overall_status": "PASSED" if passed_invariants else "FAILED",
        "invariants_passed": passed_invariants,
        "metrics": metrics,
        "details": details,
    }

    out_file = results_dir / "phase7_eval.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(eval_result, f, indent=2)

    print("\n" + "=" * 70)
    print("PHASE 7 EVALUATION E14 COMPLETE")
    print("=" * 70)
    print(f"Overall Status: {eval_result['overall_status']}")
    print(f"Duration:       {duration}s")
    print(f"Results File:   {out_file}")
    print("-" * 70)
    for k, v in metrics.items():
        print(f"  {k:55}: {v}")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    asyncio.run(run_eval())
