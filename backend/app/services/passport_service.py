"""Portable Skill Passport assembling candidate-selected evidence with explicit provenance."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import secrets
from io import BytesIO
from typing import Any, Dict, List, Optional, Set
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.models import (
    Analysis,
    AuditLog,
    CandidateProjectProgress,
    Job,
    PassportShareLink,
    PortfolioArtifact,
    RoadmapItem,
    SkillAssessmentAttempt,
    User,
)
from app.services.candidate_context import load_candidate_scoring_context
from app.services.profile_service import ensure_tenant_rls
from app.services.project_service import get_catalogue_map


ALL_PASSPORT_SECTIONS = [
    "identity",
    "target_roles",
    "resume_evidence",
    "confirmed_skills",
    "assessment_evidence",
    "project_evidence",
    "portfolio_evidence",
    "roadmap_milestones",
    "analyses_summary",
]

PASSPORT_DISCLAIMER = (
    "Skillora Portable Skill Passport (Self-Assembled Career Portfolio). "
    "Separately labels resume-extracted claims, candidate-confirmed skills, diagnostic assessment checks, "
    "and submitted project deliverables. This document is NOT an accredited academic credential, license, "
    "or external third-party certification."
)


async def build_skill_passport(
    db: AsyncSession,
    user: User,
    selected_sections: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Assemble portable candidate skill passport excluding raw resume text by default."""
    await ensure_tenant_rls(db, user.tenant_id)
    include: Set[str] = (
        {s for s in selected_sections if s in ALL_PASSPORT_SECTIONS}
        if selected_sections is not None
        else set(ALL_PASSPORT_SECTIONS)
    )

    ctx = await load_candidate_scoring_context(db, user)
    profile = ctx["profile"]
    cand_skills = ctx["candidate_skills"]

    resume_evidence = [
        {
            "canonical_skill_id": s.get("canonical_id"),
            "skill_name": s.get("skill_name"),
            "section": s.get("section"),
            "evidence_type": "resume_evidence",
            "evidence_snippet": (s.get("sentence_text") or "")[:180] or None,
        }
        for s in cand_skills
        if s.get("source") != "user_confirmed" and s.get("section") != "user_confirmed"
    ]

    confirmed_skills = list(profile.user_confirmed_skills or []) if profile else []

    attempts_rows = (
        await db.execute(
            select(SkillAssessmentAttempt)
            .where(
                SkillAssessmentAttempt.tenant_id == user.tenant_id,
                SkillAssessmentAttempt.user_id == user.id,
                SkillAssessmentAttempt.status == "submitted",
            )
            .order_by(SkillAssessmentAttempt.submitted_at.desc())
            .limit(30)
        )
    ).scalars().all()
    assessment_evidence = [
        {
            "attempt_id": a.id,
            "canonical_skill_id": a.canonical_skill_id,
            "skill_name": a.skill_name,
            "percentage": a.percentage,
            "content_origin": a.content_origin,
            "is_validated_exam": a.is_validated_exam,
            "evidence_type": "assessment_evidence",
            "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
        }
        for a in attempts_rows
    ]

    cat_map = get_catalogue_map()
    proj_rows = (
        await db.execute(
            select(CandidateProjectProgress)
            .where(
                CandidateProjectProgress.tenant_id == user.tenant_id,
                CandidateProjectProgress.user_id == user.id,
            )
            .order_by(CandidateProjectProgress.updated_at.desc())
        )
    ).scalars().all()
    project_evidence = [
        {
            "project_id": p.project_id,
            "title": (cat_map.get(p.project_id) or {}).get("title") or p.project_id,
            "status": p.status,
            "target_skills": p.target_skills or [],
            "evidence_url": p.evidence_url,
            "evidence_summary": (p.evidence_text or "")[:240] or None,
            "evidence_type": "project_evidence",
            "completed_at": p.completed_at.isoformat() if p.completed_at else None,
        }
        for p in proj_rows
    ]

    milestone_rows = (
        await db.execute(
            select(RoadmapItem)
            .join(Analysis, RoadmapItem.analysis_id == Analysis.id)
            .where(
                RoadmapItem.tenant_id == user.tenant_id,
                Analysis.user_id == user.id,
                RoadmapItem.completed.is_(True),
            )
            .order_by(RoadmapItem.completed_at.desc())
            .limit(30)
        )
    ).scalars().all()
    roadmap_milestones = [
        {
            "id": m.id,
            "title": m.title,
            "target_skill": m.target_skill,
            "phase_name": m.phase_name,
            "completed_at": m.completed_at.isoformat() if m.completed_at else None,
        }
        for m in milestone_rows
    ]

    portfolio_rows = (
        await db.execute(
            select(PortfolioArtifact)
            .where(
                PortfolioArtifact.tenant_id == user.tenant_id,
                PortfolioArtifact.user_id == user.id,
                PortfolioArtifact.user_confirmed_contribution.is_(True),
            )
            .order_by(PortfolioArtifact.updated_at.desc())
            .limit(25)
        )
    ).scalars().all()
    portfolio_evidence = [
        {
            "artifact_id": p.id,
            "title": p.title,
            "source_type": p.source_type,
            "url": p.url,
            "contribution_role": p.contribution_role,
            "confirmed_skills": p.confirmed_skills or [],
            "evidence_type": "portfolio_confirmed",
            "synced_at": p.synced_at.isoformat() if p.synced_at else None,
        }
        for p in portfolio_rows
    ]

    analysis_rows = (
        await db.execute(
            select(Analysis, Job.title, Job.company)
            .join(Job, Analysis.job_id == Job.id)
            .where(Analysis.tenant_id == user.tenant_id, Analysis.user_id == user.id)
            .order_by(Analysis.created_at.desc())
            .limit(5)
        )
    ).all()
    analyses_summary = [
        {
            "analysis_id": a.id,
            "target_role": j_title,
            "company": j_company,
            "compatibility_score": round(a.readiness_raw, 1) if a.readiness_raw is not None else None,
            "partial": bool(a.partial),
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a, j_title, j_company in analysis_rows
    ]

    identity_section = {
        "display_name": (profile.display_name if profile else None) or user.email.split("@")[0].title(),
        "headline": profile.headline if profile else None,
        "career_summary": profile.career_summary if profile else None,
        "experience_years": ctx["candidate_years"],
        "experience_years_source": ctx["years_source"],
        "preferred_locations": (profile.preferred_locations or []) if profile else [],
    }
    target_roles_section = {
        "target_role": profile.target_role if profile else None,
        "target_career_path": profile.target_career_path if profile else None,
        "preferred_employment_type": profile.preferred_employment_type if profile else None,
        "career_interests": (profile.career_interests or []) if profile else [],
    }

    passport: Dict[str, Any] = {
        "schema_version": "skillora-passport-2.0",
        "passport_version": "2.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "raw_resume_excluded": True,
        "included_sections": sorted(include),
        "available_sections": ALL_PASSPORT_SECTIONS,
        "disclaimer": PASSPORT_DISCLAIMER,
        "evidence_counts": {
            "resume_extracted_skills": len(resume_evidence),
            "user_confirmed_skills": len(confirmed_skills),
            "assessment_attempts": len(assessment_evidence),
            "projects_tracked": len(project_evidence),
            "portfolio_confirmed": len(portfolio_evidence),
            "completed_milestones": len(roadmap_milestones),
        },
        "identity": identity_section if "identity" in include else None,
        "target_roles": target_roles_section if "target_roles" in include else None,
        "resume_evidence": resume_evidence if "resume_evidence" in include else [],
        "confirmed_skills": confirmed_skills if "confirmed_skills" in include else [],
        "assessment_evidence": assessment_evidence if "assessment_evidence" in include else [],
        "project_evidence": project_evidence if "project_evidence" in include else [],
        "portfolio_evidence": portfolio_evidence if "portfolio_evidence" in include else [],
        "roadmap_milestones": roadmap_milestones if "roadmap_milestones" in include else [],
        "analyses_summary": analyses_summary if "analyses_summary" in include else [],
    }
    passport["integrity"] = _compute_passport_integrity(passport)
    return passport


def _passport_hmac_key() -> bytes:
    raw = (settings.SECRET_KEY or settings.JWT_SECRET or settings.PII_ENCRYPTION_KEY or "skillora-dev-passport-hmac").encode("utf-8")
    return hashlib.sha256(b"skillora-passport-hmac-v2|" + raw).digest()


def _compute_passport_integrity(passport_payload: Dict[str, Any]) -> Dict[str, Any]:
    body = {k: v for k, v in passport_payload.items() if k != "integrity"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    payload_hash = hashlib.sha256(canonical).hexdigest()
    sig = hmac.new(_passport_hmac_key(), canonical, hashlib.sha256).hexdigest()
    return {
        "algorithm": "HMAC-SHA256",
        "payload_sha256": payload_hash,
        "signature_hmac_sha256": sig,
        "trust_model": "self_assembled_tamper_evident",
        "disclaimer": (
            "Verifies payload integrity against this SKILLORA server key since export; "
            "not an external accredited credential authority."
        ),
    }


def verify_passport_integrity(passport_payload: Dict[str, Any]) -> Dict[str, Any]:
    if isinstance(passport_payload.get("passport"), dict):
        passport_payload = passport_payload["passport"]
    integrity = passport_payload.get("integrity")
    if not isinstance(integrity, dict) or not integrity.get("signature_hmac_sha256"):
        return {
            "valid": False,
            "reason": "MISSING_INTEGRITY_ENVELOPE",
            "algorithm": None,
        }
    expected = _compute_passport_integrity(passport_payload)
    sig_ok = hmac.compare_digest(
        str(integrity.get("signature_hmac_sha256") or ""),
        expected["signature_hmac_sha256"],
    )
    hash_ok = hmac.compare_digest(
        str(integrity.get("payload_sha256") or ""),
        expected["payload_sha256"],
    )
    return {
        "valid": bool(sig_ok and hash_ok),
        "reason": "INTEGRITY_VERIFIED" if (sig_ok and hash_ok) else "TAMPERED_OR_KEY_MISMATCH",
        "algorithm": integrity.get("algorithm", "HMAC-SHA256"),
        "passport_version": passport_payload.get("passport_version") or passport_payload.get("schema_version"),
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


def _hash_share_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()


async def create_passport_share_link(
    db: AsyncSession,
    user: User,
    *,
    label: str = "Portable Skill Passport Share",
    selected_sections: Optional[List[str]] = None,
    expires_in_days: int = 14,
) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    sections = (
        [s for s in selected_sections if s in ALL_PASSPORT_SECTIONS]
        if selected_sections
        else list(ALL_PASSPORT_SECTIONS)
    )
    days = max(1, min(int(expires_in_days), 180))
    now = datetime.now(timezone.utc)
    raw_token = f"skp_{secrets.token_urlsafe(24)}"
    link = PassportShareLink(
        tenant_id=user.tenant_id,
        user_id=user.id,
        token_hash=_hash_share_token(raw_token),
        label=label.strip()[:160] or "Portable Skill Passport Share",
        selected_sections=sections,
        status="active",
        expires_at=now + timedelta(days=days),
    )
    db.add(link)
    await db.flush()
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="PASSPORT_SHARE_LINK_CREATED",
            resource_type="passport_share_link",
            resource_id=link.id,
        )
    )
    payload = {
        "id": link.id,
        "label": link.label,
        "selected_sections": link.selected_sections or [],
        "status": link.status,
        "expires_at": link.expires_at.isoformat(),
        "share_token": raw_token,
        "share_path": f"/api/v1/passport/shared/{raw_token}",
        "created_at": link.created_at.isoformat() if link.created_at else now.isoformat(),
    }
    await db.commit()
    return payload


async def list_passport_share_links(db: AsyncSession, user: User) -> List[Dict[str, Any]]:
    await ensure_tenant_rls(db, user.tenant_id)
    rows = (
        await db.execute(
            select(PassportShareLink)
            .where(PassportShareLink.tenant_id == user.tenant_id, PassportShareLink.user_id == user.id)
            .order_by(PassportShareLink.created_at.desc())
            .limit(30)
        )
    ).scalars().all()
    now = datetime.now(timezone.utc)
    return [
        {
            "id": r.id,
            "label": r.label,
            "selected_sections": r.selected_sections or [],
            "status": (
                "expired"
                if (r.status == "active" and r.expires_at and r.expires_at <= now)
                else r.status
            ),
            "expires_at": r.expires_at.isoformat() if r.expires_at else None,
            "revoked_at": r.revoked_at.isoformat() if r.revoked_at else None,
            "access_count": int(r.access_count or 0),
            "last_accessed_at": r.last_accessed_at.isoformat() if r.last_accessed_at else None,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]


async def revoke_passport_share_link(db: AsyncSession, user: User, link_id: str) -> Dict[str, Any]:
    await ensure_tenant_rls(db, user.tenant_id)
    link = (
        await db.execute(
            select(PassportShareLink).where(
                PassportShareLink.id == link_id,
                PassportShareLink.tenant_id == user.tenant_id,
                PassportShareLink.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not link:
        raise ValueError("Passport share link not found")
    now = datetime.now(timezone.utc)
    link.status = "revoked"
    link.revoked_at = now
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="PASSPORT_SHARE_LINK_REVOKED",
            resource_type="passport_share_link",
            resource_id=link.id,
        )
    )
    await db.commit()
    return {"id": link.id, "status": "revoked", "revoked_at": now.isoformat()}


async def resolve_shared_passport(db: AsyncSession, raw_token: str) -> Dict[str, Any]:
    """Resolve an active, unrevoked shared passport link via RLS-safe SECURITY DEFINER helper."""
    th = _hash_share_token(raw_token)
    row = (
        await db.execute(
            text(
                "SELECT id, tenant_id, user_id, selected_sections, status, expires_at, revoked_at "
                "FROM lookup_passport_share_by_hash(:h)"
            ),
            {"h": th},
        )
    ).fetchone()
    if not row:
        raise LookupError("Passport share link not found")
    link_id, tenant_id, user_id, selected_sections, st, expires_at, revoked_at = row
    now = datetime.now(timezone.utc)
    if st != "active" or revoked_at is not None:
        raise PermissionError("Passport share link has been revoked")
    if expires_at is not None:
        exp_dt = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
        if exp_dt <= now:
            raise PermissionError("Passport share link has expired")

    await ensure_tenant_rls(db, str(tenant_id))
    owner = (await db.execute(select(User).where(User.id == str(user_id)))).scalar_one_or_none()
    if not owner:
        raise LookupError("Passport owner not found")
    passport = await build_skill_passport(db, owner, selected_sections=list(selected_sections or ALL_PASSPORT_SECTIONS))
    passport["shared_link"] = {
        "share_id": str(link_id),
        "expires_at": exp_dt.isoformat() if expires_at else None,
        "selected_sections": list(selected_sections or ALL_PASSPORT_SECTIONS),
    }
    await db.commit()
    return passport


def export_passport_pdf(passport: Dict[str, Any]) -> bytes:
    """Render portable skill passport into clean multi-section ReportLab PDF."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, topMargin=36, bottomMargin=42, leftMargin=42, rightMargin=42)
    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0A1628")
    cyan = colors.HexColor("#00A896")
    muted = colors.HexColor("#4B5563")

    h_title = ParagraphStyle("PTitle", parent=styles["Heading1"], textColor=colors.white, fontSize=16, spaceAfter=4)
    h_sub = ParagraphStyle("PSub", parent=styles["Normal"], textColor=colors.HexColor("#9CEAEF"), fontSize=9)
    h_sec = ParagraphStyle("PSec", parent=styles["Heading2"], textColor=navy, fontSize=12, spaceBefore=12, spaceAfter=6)
    body = ParagraphStyle("PBody", parent=styles["Normal"], textColor=colors.HexColor("#111827"), fontSize=9.5, leading=13)
    disc_style = ParagraphStyle("PDisc", parent=styles["Normal"], textColor=muted, fontSize=8, leading=11)

    ident = passport.get("identity") or {}
    name = ident.get("display_name") or "Candidate"
    headline = ident.get("headline") or "Portable Career Evidence Summary"

    banner = Table(
        [[Paragraph(f"SKILLORA PORTABLE SKILL PASSPORT — {name}", h_title)], [Paragraph(headline, h_sub)]],
        colWidths=[525],
    )
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), navy),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )

    story: List[Any] = [banner, Spacer(1, 10)]

    if passport.get("identity"):
        yrs = ident.get("experience_years")
        yrs_txt = f"{yrs} yrs ({ident.get('experience_years_source')})" if yrs is not None else "Not specified"
        story.append(Paragraph("Candidate Context", h_sec))
        story.append(Paragraph(f"Experience: {yrs_txt}", body))
        if ident.get("career_summary"):
            story.append(Paragraph(str(ident["career_summary"]), body))

    tr = passport.get("target_roles") or {}
    if tr.get("target_role") or tr.get("target_career_path"):
        story.append(Paragraph("Target Career Direction", h_sec))
        story.append(
            Paragraph(
                f"Target Role: {tr.get('target_role') or 'Not set'} | Career Path: {tr.get('target_career_path') or 'Not set'}",
                body,
            )
        )

    confirmed = passport.get("confirmed_skills") or []
    if confirmed:
        story.append(Paragraph("User-Confirmed Skills (source: user_confirmed)", h_sec))
        story.append(Paragraph(", ".join(str(s.get("skill_name")) for s in confirmed), body))

    res_ev = passport.get("resume_evidence") or []
    if res_ev:
        story.append(Paragraph("Resume-Extracted Skills (source: resume_evidence, uncertified)", h_sec))
        story.append(Paragraph(", ".join(str(s.get("skill_name")) for s in res_ev[:40]), body))

    ass_ev = passport.get("assessment_evidence") or []
    if ass_ev:
        story.append(Paragraph("Assessment Checks (source: assessment_evidence)", h_sec))
        rows = [["Skill", "Score", "Origin", "Date"]]
        for a in ass_ev[:15]:
            rows.append(
                [
                    str(a.get("skill_name")),
                    f"{a.get('percentage')}%",
                    str(a.get("content_origin")),
                    str((a.get("submitted_at") or "")[:10]),
                ]
            )
        tbl = Table(rows, colWidths=[170, 75, 175, 105])
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), cyan),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("PADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(tbl)

    proj_ev = passport.get("project_evidence") or []
    if proj_ev:
        story.append(Paragraph("Portfolio Project Evidence (source: project_evidence)", h_sec))
        for p in proj_ev[:10]:
            story.append(
                Paragraph(
                    f"• <b>{p.get('title')}</b> [{p.get('status')}] — Skills: {', '.join(p.get('target_skills') or [])}",
                    body,
                )
            )

    story.append(Spacer(1, 14))
    story.append(Paragraph(passport.get("disclaimer") or PASSPORT_DISCLAIMER, disc_style))
    doc.build(story)
    return buf.getvalue()

