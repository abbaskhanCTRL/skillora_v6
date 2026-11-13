"""
Phase 7: Institutional Career Intelligence, Multi-Tenant Workspaces, and Workforce Analytics Test Suite
Verifies:
  1. Organization onboarding, tenant provisioning, owner membership.
  2. Membership lifecycle: invite, accept, role check, revoke.
  3. Multi-tenant isolation between distinct institutions.
  4. Department, Academic Program, and Cohort hierarchy with CSV onboarding.
  5. Candidate Consent Sharing: granular scopes, access enforcement, instant revocation.
  6. Curriculum Intelligence: course creation, AI skill extraction, human-in-the-loop review.
  7. Curriculum-to-Market Gap Analysis against real job market requirements.
  8. Privacy-Preserving Cohort Skill Intelligence with < 5 small-cell suppression and heatmaps.
  9. Career Advisor Workspace with AES-256 encrypted advisor notes.
 10. Institutional Roadmap Templates and personalized candidate adoption.
 11. Descriptive Placement Outcome Analytics with n >= 30 cohort protection.
 12. Institutional Reports and CSV Document Exports.
"""

import sys
from pathlib import Path

# Ensure backend root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import io
import uuid
import pytest
from httpx import AsyncClient, ASGITransport
from sqlalchemy import select, text

from app.main import app
from app.core.database import AsyncSessionLocal
from app.models.models import (
    User,
    Organization,
    OrganizationMembership,
    InstitutionalDepartment,
    AcademicProgram,
    InstitutionalCohort,
    CurriculumCourse,
    CourseSkillMapping,
    AdvisorNote,
    InstitutionalRoadmapTemplate,
    InstitutionalDataShare,
    Job,
    JobRequirement,
    generate_uuid,
    utc_now,
)


@pytest.fixture
def anyio_backend():
    return "asyncio"


async def _create_test_user(client: AsyncClient, prefix: str = "inst_user") -> dict:
    email = f"{prefix}_{uuid.uuid4().hex[:8]}@apex.edu"
    password = "StrongPassword123!"
    resp = await client.post("/api/v1/auth/register", json={
        "email": email,
        "password": password,
        "tenant_name": f"{prefix}_tenant"
    })
    assert resp.status_code == 200, f"User registration failed: {resp.text}"
    data = resp.json()["data"]
    return {
        "email": email,
        "password": password,
        "token": data["access_token"],
        "user_id": data["user_id"],
        "tenant_id": data["tenant_id"],
    }


@pytest.mark.anyio
async def test_organization_creation_and_owner_membership():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        user = await _create_test_user(client, "apex_owner")

        # Create organization
        resp = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {user['token']}"},
            json={
                "name": "Apex University",
                "org_type": "university",
                "domain": "apex.edu",
                "settings": {"allow_student_self_registration": False}
            }
        )
        assert resp.status_code in [200, 201], f"Org creation failed: {resp.text}"
        data = resp.json()["data"]
        org_id = data["id"]
        assert data["name"] == "Apex University"
        assert data["org_type"] == "university"
        assert data["tenant_id"] is not None

        # Verify user has membership as 'owner'
        m_resp = await client.get(
            f"/api/v1/institutions/{org_id}/memberships",
            headers={"Authorization": f"Bearer {user['token']}"}
        )
        assert m_resp.status_code == 200
        members = m_resp.json()["data"]
        assert len(members) >= 1
        owner_mem = next((m for m in members if m["user_id"] == user["user_id"]), None)
        assert owner_mem is not None
        assert owner_mem["role"] in ["owner", "org_owner"]
        assert owner_mem["status"] == "active"


@pytest.mark.anyio
async def test_membership_invitation_lifecycle():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        owner = await _create_test_user(client, "org_admin")
        advisor = await _create_test_user(client, "advisor_invitee")

        # 1. Create Org
        org_resp = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"name": "Metropolitan Institute", "org_type": "college"}
        )
        org_id = org_resp.json()["data"]["id"]

        # 2. Invite advisor
        inv_resp = await client.post(
            f"/api/v1/institutions/{org_id}/memberships/invite",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"email": advisor["email"], "role": "advisor"}
        )
        assert inv_resp.status_code == 200
        inv_data = inv_resp.json()["data"]
        token = inv_data["invitation_token"]
        assert inv_data["status"] == "invited"
        assert token is not None

        # 3. Accept invitation with advisor user
        accept_resp = await client.post(
            "/api/v1/institutions/invitations/accept",
            headers={"Authorization": f"Bearer {advisor['token']}"},
            json={"token": token}
        )
        assert accept_resp.status_code == 200
        acc_data = accept_resp.json()["data"]
        assert acc_data["status"] == "active"
        assert acc_data["role"] == "advisor"
        assert acc_data["user_id"] == advisor["user_id"]

        # 4. Revoke membership by owner
        mem_id = acc_data["id"]
        rev_resp = await client.post(
            f"/api/v1/institutions/{org_id}/memberships/{mem_id}/revoke",
            headers={"Authorization": f"Bearer {owner['token']}"}
        )
        assert rev_resp.status_code == 200
        assert rev_resp.json()["data"]["status"] == "revoked"


@pytest.mark.anyio
async def test_cross_institution_isolation():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        user_a = await _create_test_user(client, "owner_a")
        user_b = await _create_test_user(client, "owner_b")

        # Org A
        resp_a = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {user_a['token']}"},
            json={"name": "Alpha University", "org_type": "university"}
        )
        org_a_id = resp_a.json()["data"]["id"]

        # Org B
        resp_b = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {user_b['token']}"},
            json={"name": "Beta Institute", "org_type": "college"}
        )
        org_b_id = resp_b.json()["data"]["id"]

        # User A creates Department in Org A
        dept_resp = await client.post(
            f"/api/v1/institutions/{org_a_id}/departments",
            headers={"Authorization": f"Bearer {user_a['token']}"},
            json={"name": "Dept of Electrical Engineering", "code": "EE"}
        )
        assert dept_resp.status_code in [200, 201]

        # User B (different org) attempts to view or modify Org A's departments
        unauth_resp = await client.get(
            f"/api/v1/institutions/{org_a_id}/departments",
            headers={"Authorization": f"Bearer {user_b['token']}"}
        )
        # Should be forbidden because user B has no membership in Org A
        assert unauth_resp.status_code in [403, 404]

        # User B attempts to create department in Org A
        unauth_create = await client.post(
            f"/api/v1/institutions/{org_a_id}/departments",
            headers={"Authorization": f"Bearer {user_b['token']}"},
            json={"name": "Malicious Department", "code": "MAL"}
        )
        assert unauth_create.status_code in [403, 404]


@pytest.mark.anyio
async def test_department_program_cohort_student_onboarding():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        owner = await _create_test_user(client, "stem_owner")

        # 1. Org
        org_resp = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"name": "State Tech University", "org_type": "university"}
        )
        org_id = org_resp.json()["data"]["id"]

        # 2. Department
        dept_resp = await client.post(
            f"/api/v1/institutions/{org_id}/departments",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"name": "Computer Science", "code": "CS"}
        )
        assert dept_resp.status_code in [200, 201]
        dept_id = dept_resp.json()["data"]["id"]

        # 3. Program
        prog_resp = await client.post(
            f"/api/v1/institutions/{org_id}/programs",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"department_id": dept_id, "name": "B.S. in Software Engineering", "code": "BS-SE", "degree_level": "bachelor"}
        )
        assert prog_resp.status_code in [200, 201]
        prog_id = prog_resp.json()["data"]["id"]

        # 4. Cohort
        cohort_resp = await client.post(
            f"/api/v1/institutions/{org_id}/cohorts",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"program_id": prog_id, "name": "Class of 2026", "graduation_year": 2026, "academic_term": "Fall 2026"}
        )
        assert cohort_resp.status_code in [200, 201]
        cohort_id = cohort_resp.json()["data"]["id"]

        # 5. Add student manually
        student = await _create_test_user(client, "student_cs")
        add_resp = await client.post(
            f"/api/v1/institutions/{org_id}/cohorts/{cohort_id}/students",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"student_user_id": student["user_id"], "student_identifier": "STU-1001"}
        )
        assert add_resp.status_code in [200, 201]
        assert add_resp.json()["data"]["student_identifier"] == "STU-1001"

        # 6. Bulk CSV student import
        csv_content = "name,email,student_id\nAlice Smith,alice@statetech.edu,STU-2001\nBob Jones,bob@statetech.edu,STU-2002\n"
        csv_file = io.BytesIO(csv_content.encode("utf-8"))
        import_resp = await client.post(
            f"/api/v1/institutions/{org_id}/import/students-csv?cohort_id={cohort_id}",
            headers={"Authorization": f"Bearer {owner['token']}"},
            files={"file": ("students.csv", csv_file, "text/csv")}
        )
        assert import_resp.status_code == 200
        import_data = import_resp.json()["data"]
        assert import_data["processed_count"] == 2
        assert import_data["success_count"] == 2


@pytest.mark.anyio
async def test_candidate_consent_data_sharing_and_revocation():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        owner = await _create_test_user(client, "consent_owner")
        student = await _create_test_user(client, "candidate_consenting")
        stranger = await _create_test_user(client, "candidate_unshared")

        # 1. Org & Cohort
        org_resp = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"name": "Polytechnic College", "org_type": "college"}
        )
        org_id = org_resp.json()["data"]["id"]

        # 2. Stranger attempts to be viewed by Advisor without consent -> 403 Forbidden
        view_stranger = await client.get(
            f"/api/v1/institutions/{org_id}/advisor/students/{stranger['user_id']}/profile",
            headers={"Authorization": f"Bearer {owner['token']}"}
        )
        assert view_stranger.status_code == 403, "Unconsented student profile view must be strictly forbidden"

        # 3. Student grants consent share with scopes ["skills", "gap_analysis"]
        share_resp = await client.post(
            "/api/v1/institutions/shares",
            headers={"Authorization": f"Bearer {student['token']}"},
            json={
                "organization_id": org_id,
                "share_scopes": ["skills", "gap_analysis"],
                "expires_days": 30
            }
        )
        assert share_resp.status_code in [200, 201]
        share_data = share_resp.json()["data"]
        share_id = share_data["id"]
        assert share_data["status"] == "active"
        assert "skills" in share_data["share_scopes"]

        # 4. Advisor views consented student profile -> succeeds and is scoped
        view_consented = await client.get(
            f"/api/v1/institutions/{org_id}/advisor/students/{student['user_id']}/profile",
            headers={"Authorization": f"Bearer {owner['token']}"}
        )
        assert view_consented.status_code == 200
        prof_data = view_consented.json()["data"]
        assert prof_data["student_user_id"] == student["user_id"]
        assert "skills" in prof_data["shared_scopes"]
        assert "profile" not in prof_data["shared_scopes"]

        # 5. Student revokes share
        revoke_resp = await client.post(
            f"/api/v1/institutions/shares/{share_id}/revoke",
            headers={"Authorization": f"Bearer {student['token']}"}
        )
        assert revoke_resp.status_code == 200
        assert revoke_resp.json()["data"]["status"] == "revoked"

        # 6. Advisor attempts to view profile again -> 403 Forbidden
        view_after_revoke = await client.get(
            f"/api/v1/institutions/{org_id}/advisor/students/{student['user_id']}/profile",
            headers={"Authorization": f"Bearer {owner['token']}"}
        )
        assert view_after_revoke.status_code == 403, "Revoked share must immediately block advisor access"


@pytest.mark.anyio
async def test_curriculum_intelligence_course_and_skill_extraction():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        owner = await _create_test_user(client, "curr_owner")

        # Org & Program
        org_resp = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"name": "Institute of Informatics", "org_type": "university"}
        )
        org_id = org_resp.json()["data"]["id"]

        dept_resp = await client.post(
            f"/api/v1/institutions/{org_id}/departments",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"name": "Computing", "code": "COMP"}
        )
        assert dept_resp.status_code in [200, 201]
        dept_id = dept_resp.json()["data"]["id"]

        prog_resp = await client.post(
            f"/api/v1/institutions/{org_id}/programs",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"department_id": dept_id, "name": "B.S. Computer Science", "code": "CS-BS"}
        )
        assert prog_resp.status_code in [200, 201]
        prog_id = prog_resp.json()["data"]["id"]

        # 1. Create course
        course_resp = await client.post(
            f"/api/v1/institutions/{org_id}/programs/{prog_id}/courses",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={
                "course_code": "CS-204",
                "course_name": "Web Systems and Database Engineering",
                "description": "Full stack development using Python, FastAPI, and PostgreSQL database with Docker containers.",
                "learning_outcomes": [
                    "Design relational schemas using PostgreSQL",
                    "Build REST APIs with Python",
                    "Deploy services using Docker"
                ],
                "credits": 4.0
            }
        )
        assert course_resp.status_code in [200, 201]
        course_id = course_resp.json()["data"]["id"]

        # 2. Run AI Skill Extraction from syllabus text
        syllabus_text = "Course covers Python scripting, FastAPI asynchronous web services, Docker orchestration, and PostgreSQL database storage."
        extract_resp = await client.post(
            f"/api/v1/institutions/{org_id}/courses/{course_id}/extract-skills",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"syllabus_text": syllabus_text}
        )
        assert extract_resp.status_code == 200
        mappings = extract_resp.json()["data"]
        assert len(mappings) >= 2, f"Expected at least 2 extracted skills, got {len(mappings)}"
        first_mapping = mappings[0]
        assert first_mapping["review_status"] == "pending_review"
        assert first_mapping["source_type"] == "ai_extracted"

        # 3. Approve the first mapping
        rev_resp = await client.post(
            f"/api/v1/institutions/{org_id}/courses/{course_id}/mappings/{first_mapping['id']}/review",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"review_status": "approved"}
        )
        assert rev_resp.status_code == 200
        assert rev_resp.json()["data"]["review_status"] == "approved"

        # 4. Add a manual skill mapping
        manual_resp = await client.post(
            f"/api/v1/institutions/{org_id}/courses/{course_id}/mappings/manual",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={
                "canonical_skill_id": "git",
                "mapping_category": "secondary",
                "notes": "Version control required for all homework submissions"
            }
        )
        assert manual_resp.status_code in [200, 201]
        assert manual_resp.json()["data"]["review_status"] == "approved"
        assert manual_resp.json()["data"]["source_type"] in ["manual", "manual_entry"]

        # 5. Program coverage check
        cov_resp = await client.get(
            f"/api/v1/institutions/{org_id}/programs/{prog_id}/coverage",
            headers={"Authorization": f"Bearer {owner['token']}"}
        )
        assert cov_resp.status_code == 200
        cov_data = cov_resp.json()["data"]
        assert cov_data["total_courses"] >= 1
        assert cov_data["unique_canonical_skills_count"] >= 1


@pytest.mark.anyio
async def test_curriculum_to_market_gap_analysis():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        owner = await _create_test_user(client, "gap_owner")

        # 1. Org & Program
        org_resp = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"name": "Metropolitan University", "org_type": "university"}
        )
        org_id = org_resp.json()["data"]["id"]

        dept_resp = await client.post(
            f"/api/v1/institutions/{org_id}/departments",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"name": "Software Dept", "code": "SD"}
        )
        assert dept_resp.status_code in [200, 201]
        dept_id = dept_resp.json()["data"]["id"]

        prog_resp = await client.post(
            f"/api/v1/institutions/{org_id}/programs",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"department_id": dept_id, "name": "Applied Software Engineering", "code": "ASE"}
        )
        assert prog_resp.status_code in [200, 201]
        prog_id = prog_resp.json()["data"]["id"]

        # 2. Add course with approved Python and Git
        c_resp = await client.post(
            f"/api/v1/institutions/{org_id}/programs/{prog_id}/courses",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"course_code": "ASE-101", "course_name": "Python Development", "credits": 3.0}
        )
        assert c_resp.status_code in [200, 201]
        course_id = c_resp.json()["data"]["id"]

        await client.post(
            f"/api/v1/institutions/{org_id}/courses/{course_id}/mappings/manual",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"canonical_skill_id": "python", "mapping_category": "primary"}
        )

        # 3. Insert real Job with requirements in the database to test market-gap analyzer
        async with AsyncSessionLocal() as db:
            org_row = (await db.execute(select(Organization).where(Organization.id == org_id))).scalars().first()
            org_tenant_id = org_row.tenant_id
            await db.execute(text(f"SELECT set_config('app.current_tenant', '{org_tenant_id}', false)"))

            job = Job(
                id=generate_uuid(),
                tenant_id=org_tenant_id,
                title="Cloud Infrastructure & Backend Engineer",
                company="Nexus Systems",
                location="San Francisco, CA",
                description="Looking for Python, Kubernetes, and AWS specialists.",
                is_active=True,
            )
            db.add(job)
            await db.flush()

            req_python = JobRequirement(
                id=generate_uuid(),
                tenant_id=org_tenant_id,
                job_id=job.id,
                skill_name="Python",
                canonical_id="python",
                importance="required",
            )
            req_k8s = JobRequirement(
                id=generate_uuid(),
                tenant_id=org_tenant_id,
                job_id=job.id,
                skill_name="Kubernetes",
                canonical_id="kubernetes",
                importance="required",
            )
            req_aws = JobRequirement(
                id=generate_uuid(),
                tenant_id=org_tenant_id,
                job_id=job.id,
                skill_name="AWS",
                canonical_id="aws",
                importance="preferred",
            )
            db.add_all([req_python, req_k8s, req_aws])
            await db.commit()

        # 4. Run Curriculum-to-Market Gap Analysis
        gap_resp = await client.post(
            f"/api/v1/institutions/{org_id}/programs/{prog_id}/market-gap",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"target_role": "Cloud Infrastructure", "min_jobs_sample": 1}
        )
        assert gap_resp.status_code == 200
        gap_data = gap_resp.json()["data"]

        # Verify gap structure
        assert "critical_gaps" in gap_data
        assert "important_gaps" in gap_data
        assert "curriculum_surplus" in gap_data
        assert "actionable_recommendations" in gap_data
        assert "market_alignment_score" in gap_data

        # Kubernetes should be in critical gaps since curriculum only maps Python
        critical_gap_ids = [g["canonical_skill_id"] for g in gap_data["critical_gaps"]]
        assert "kubernetes" in critical_gap_ids, f"Expected 'kubernetes' in critical gaps: {critical_gap_ids}"


@pytest.mark.anyio
async def test_privacy_preserving_cohort_skill_intelligence():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        owner = await _create_test_user(client, "priv_owner")

        # Org, Program, Cohort
        org_resp = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"name": "Privacy Institute", "org_type": "college"}
        )
        org_id = org_resp.json()["data"]["id"]

        dept_resp = await client.post(
            f"/api/v1/institutions/{org_id}/departments",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"name": "Analytics Dept", "code": "AD"}
        )
        dept_id = dept_resp.json()["data"]["id"]

        prog_resp = await client.post(
            f"/api/v1/institutions/{org_id}/programs",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"department_id": dept_id, "name": "B.S. Data Science", "code": "BDS"}
        )
        prog_id = prog_resp.json()["data"]["id"]

        cohort_resp = await client.post(
            f"/api/v1/institutions/{org_id}/cohorts",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"program_id": prog_id, "name": "Data Cohort 2026", "graduation_year": 2026}
        )
        cohort_id = cohort_resp.json()["data"]["id"]

        # 1. Fetch cohort aggregate skills with < 5 small-cell suppression
        agg_resp = await client.get(
            f"/api/v1/institutions/{org_id}/cohorts/{cohort_id}/skills/aggregate",
            headers={"Authorization": f"Bearer {owner['token']}"}
        )
        assert agg_resp.status_code == 200
        agg_data = agg_resp.json()["data"]
        assert "skills" in agg_data
        assert "privacy_note" in agg_data

        # If any skills present, verify small counts are suppressed
        for s in agg_data["skills"]:
            if s.get("student_count") != "< 5":
                assert int(s["student_count"]) >= 5

        # 2. Fetch cohort heatmap
        heat_resp = await client.get(
            f"/api/v1/institutions/{org_id}/cohorts/heatmap",
            headers={"Authorization": f"Bearer {owner['token']}"}
        )
        assert heat_resp.status_code == 200
        heat_data = heat_resp.json()["data"]
        assert "skills" in heat_data
        assert "matrix" in heat_data
        assert "cohorts" in heat_data


@pytest.mark.anyio
async def test_career_advisor_workspace_and_encrypted_notes():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        owner = await _create_test_user(client, "adv_owner")
        student = await _create_test_user(client, "adv_student")

        # 1. Org & Cohort
        org_resp = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"name": "Career College", "org_type": "college"}
        )
        org_id = org_resp.json()["data"]["id"]

        # 2. Student grants consent to org
        await client.post(
            "/api/v1/institutions/shares",
            headers={"Authorization": f"Bearer {student['token']}"},
            json={"organization_id": org_id, "share_scopes": ["skills", "career_path", "profile"]}
        )

        # 3. Advisor posts note for student
        plaintext_note = "Student performed exceptionally well in the mock backend technical interview. Recommended AWS certification."
        note_resp = await client.post(
            f"/api/v1/institutions/{org_id}/advisor/students/{student['user_id']}/notes",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={
                "note_type": "guidance",
                "note_text": plaintext_note,
                "action_items": ["Complete AWS Cloud Practitioner module", "Update resume with Docker project"],
                "tags": ["interview", "backend"]
            }
        )
        assert note_resp.status_code == 200
        note_data = note_resp.json()["data"]
        note_id = note_data["id"]
        assert note_data["note_text"] == plaintext_note

        # 4. Verify in the database that note_text is stored encrypted
        async with AsyncSessionLocal() as db:
            org_tenant_id = org_resp.json()["data"]["tenant_id"]
            await db.execute(text("SELECT set_config('app.current_tenant', :tid, true)"), {"tid": str(org_tenant_id)})
            # Raw SQL bypasses ORM type decorators: verifies ciphertext in PostgreSQL storage
            raw_res = await db.execute(text("SELECT note_text FROM advisor_notes WHERE id = :id"), {"id": note_id})
            raw_ciphertext = raw_res.scalar()
            assert raw_ciphertext is not None
            # Raw stored text in PostgreSQL is hex-encoded AES-256 ciphertext, NOT plaintext
            assert raw_ciphertext != plaintext_note
            assert len(raw_ciphertext) > 64

            # SQLAlchemy ORM with PgpEncryptedText transparently decrypts
            stmt = select(AdvisorNote).where(AdvisorNote.id == note_id)
            res = await db.execute(stmt)
            db_note = res.scalars().first()
            assert db_note is not None
            assert db_note.note_text == plaintext_note

        # 5. Fetch notes via API -> decrypts accurately for authorized advisor
        get_resp = await client.get(
            f"/api/v1/institutions/{org_id}/advisor/students/{student['user_id']}/notes",
            headers={"Authorization": f"Bearer {owner['token']}"}
        )
        assert get_resp.status_code == 200
        notes = get_resp.json()["data"]
        assert len(notes) >= 1
        assert notes[0]["note_text"] == plaintext_note


@pytest.mark.anyio
async def test_institutional_roadmap_templates_and_adoption():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        owner = await _create_test_user(client, "rdmp_owner")
        student = await _create_test_user(client, "rdmp_student")

        # 1. Org
        org_resp = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"name": "Engineering Academy", "org_type": "university"}
        )
        org_id = org_resp.json()["data"]["id"]

        # 2. Create Roadmap Template
        tpl_resp = await client.post(
            f"/api/v1/institutions/{org_id}/roadmaps/templates",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={
                "title": "Full-Stack Web Readiness Roadmap",
                "target_role": "Full-Stack Developer",
                "description": "Standard departmental roadmap for full-stack industry preparation.",
                "target_skill_clusters": ["python", "fastapi", "postgresql", "docker", "react"],
                "milestone_weeks": 12,
                "is_published": True
            }
        )
        assert tpl_resp.status_code in [200, 201]
        tpl_data = tpl_resp.json()["data"]
        tpl_id = tpl_data["id"]
        assert tpl_data["title"] == "Full-Stack Web Readiness Roadmap"

        # 3. Student adopts the template
        adopt_resp = await client.post(
            f"/api/v1/institutions/{org_id}/roadmaps/templates/{tpl_id}/adopt",
            headers={"Authorization": f"Bearer {student['token']}"}
        )
        assert adopt_resp.status_code == 200
        adopt_data = adopt_resp.json()["data"]
        assert adopt_data["template_id"] == tpl_id
        assert adopt_data["created_items_count"] >= 3
        assert len(adopt_data["roadmap_items"]) >= 3


@pytest.mark.anyio
async def test_placement_outcomes_cohort_protection():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        owner = await _create_test_user(client, "outc_owner")

        # 1. Org
        org_resp = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"name": "Placement Test Institute", "org_type": "university"}
        )
        org_id = org_resp.json()["data"]["id"]

        # 2. Query analytics when cohort is small (n < 30)
        outc_resp = await client.get(
            f"/api/v1/institutions/{org_id}/outcomes/analytics",
            headers={"Authorization": f"Bearer {owner['token']}"}
        )
        assert outc_resp.status_code == 200
        outc_data = outc_resp.json()["data"]

        # Small sample must enforce restriction
        if outc_data["sample_size"] < 30:
            assert outc_data["restricted"] is True
            assert "Cohort size (n < 30)" in outc_data["protection_disclosure"]
        else:
            assert outc_data["restricted"] is False
            assert "placement_rate" in outc_data


@pytest.mark.anyio
async def test_institutional_reports_export_formats():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        owner = await _create_test_user(client, "rep_owner")

        # 1. Org
        org_resp = await client.post(
            "/api/v1/institutions/create",
            headers={"Authorization": f"Bearer {owner['token']}"},
            json={"name": "Reporting University", "org_type": "university"}
        )
        org_id = org_resp.json()["data"]["id"]

        # 2. JSON summary report
        json_resp = await client.get(
            f"/api/v1/institutions/{org_id}/reports/summary?format=json",
            headers={"Authorization": f"Bearer {owner['token']}"}
        )
        assert json_resp.status_code == 200
        assert json_resp.headers["content-type"].startswith("application/json")
        json_data = json_resp.json()
        org_name = json_data.get("organization_name") or json_data.get("data", {}).get("organization_name")
        assert org_name == "Reporting University"

        # 3. CSV summary report
        csv_resp = await client.get(
            f"/api/v1/institutions/{org_id}/reports/summary?format=csv",
            headers={"Authorization": f"Bearer {owner['token']}"}
        )
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]
        csv_text = csv_resp.text
        assert "Metric,Value" in csv_text
        assert "Reporting University" in csv_text
