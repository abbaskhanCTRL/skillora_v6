import os
import re
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.models import Analysis, CandidateProfile, Job, User
from app.services.profile_service import ensure_tenant_rls

router = APIRouter(prefix="/reports", tags=["Reports"])


def _fmt_pct(val: Optional[float]) -> str:
    return f"{val:.1f}%" if val is not None else "Unavailable"


def _fmt_readiness(val: Optional[float], partial: bool) -> str:
    if val is None:
        return "Unavailable (Partial Snapshot)"
    return f"{val:.1f}/100{' (Partial)' if partial else ''}"


@router.get("/{analysis_id}/pdf")
async def generate_pdf_report(
    analysis_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    await ensure_tenant_rls(db, user.tenant_id)
    stmt = (
        select(Analysis)
        .where(
            Analysis.id == analysis_id,
            Analysis.user_id == user.id,
            Analysis.tenant_id == user.tenant_id,
        )
        .options(selectinload(Analysis.gaps), selectinload(Analysis.roadmap_items))
    )
    res = await db.execute(stmt)
    analysis = res.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Analysis snapshot not found")

    profile = (
        await db.execute(
            select(CandidateProfile).where(
                CandidateProfile.user_id == user.id,
                CandidateProfile.tenant_id == user.tenant_id,
            )
        )
    ).scalar_one_or_none()
    job = (
        await db.execute(select(Job).where(Job.id == analysis.job_id))
    ).scalar_one_or_none()

    candidate_name = (profile.display_name if profile and profile.display_name else user.email.split("@")[0].title())
    job_label = f"{job.title} ({job.company or 'Employer'})" if job else f"Job ID {analysis.job_id}"

    reports_dir = os.path.join(settings.BACKEND_DIR, "reports")
    os.makedirs(reports_dir, exist_ok=True)
    safe_id = re.sub(r"[^a-zA-Z0-9_-]", "", str(analysis.id)) or "snapshot"
    pdf_filename = f"skillora_intelligence_report_{safe_id}.pdf"
    pdf_path = os.path.join(reports_dir, pdf_filename)

    # Build PDF with ReportLab
    doc = SimpleDocTemplate(
        pdf_path,
        pagesize=letter,
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=20,
        leading=24,
        textColor=colors.HexColor("#0A0A0C")
    )
    subtitle_style = ParagraphStyle(
        "ReportSubtitle",
        parent=styles["Normal"],
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor("#4A5568")
    )
    body_style = ParagraphStyle(
        "ReportBody",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#2D3748")
    )
    disclaimer_style = ParagraphStyle(
        "ReportDisclaimer",
        parent=styles["Italic"],
        fontSize=8,
        leading=11,
        textColor=colors.HexColor("#718096")
    )

    story = []

    # Header
    story.append(Paragraph("SKILLORA CAREER INTELLIGENCE DOSSIER", title_style))
    story.append(Paragraph(f"Candidate: {candidate_name} | Target Role: {job_label}", subtitle_style))
    lineage_str = (
        f"Snapshot ID: {analysis.id} | Generated: {analysis.created_at} | "
        f"Scoring v{analysis.scoring_version or '1.0'} | Embedding {getattr(analysis, 'embedding_model', None) or 'all-MiniLM-L6-v2'} | "
        f"Taxonomy v{getattr(analysis, 'taxonomy_version', None) or '1.0'}"
    )
    story.append(Paragraph(lineage_str, subtitle_style))
    story.append(Spacer(1, 14))

    # Compatibility Score Card (nullable dimensions formatted safely)
    eq_str = f"{analysis.evidence_quality:.2f}" if analysis.evidence_quality is not None else "Unavailable"
    score_data = [
        ["Compatibility Indicator", _fmt_readiness(analysis.readiness_raw, bool(analysis.partial)), "Scoring Version", str(analysis.scoring_version or "1.0")],
        ["Skill Coverage", _fmt_pct(analysis.skill_coverage), "Critical Coverage", _fmt_pct(analysis.critical_coverage)],
        ["Semantic Alignment", _fmt_pct(analysis.semantic_alignment), "Experience Fit", _fmt_pct(analysis.experience_score)],
        ["Market Alignment", _fmt_pct(analysis.market_score), "Evidence Quality", eq_str],
    ]
    t_score = Table(score_data, colWidths=[130, 130, 130, 130])
    t_score.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F7FAFC")),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#1A202C")),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
    ]))
    story.append(t_score)
    story.append(Spacer(1, 16))

    # Gap Analysis Matrix
    story.append(Paragraph("<b>PRIORITIZED SKILL GAP MATRIX</b>", subtitle_style))
    story.append(Spacer(1, 6))

    gap_rows = [["Skill", "Importance", "Candidate Proficiency", "Status", "Priority"]]
    for g in analysis.gaps[:10]:
        gap_rows.append([
            g.skill_name,
            g.importance.capitalize(),
            f"{g.user_proficiency:.0f}%",
            g.status,
            f"{g.priority:.2f}"
        ])

    t_gaps = Table(gap_rows, colWidths=[130, 95, 125, 95, 75])
    t_gaps.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2B6CB0")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EDF2F7")]),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(t_gaps)
    story.append(Spacer(1, 16))

    # 3-Phase Roadmap
    story.append(Paragraph("<b>ACTIONABLE 3-PHASE LEARNING ROADMAP</b>", subtitle_style))
    story.append(Spacer(1, 6))

    # Active roadmap items prioritized safely
    roadmap_active = [r for r in (analysis.roadmap_items or []) if getattr(r, "is_active", True)]
    roadmap_active.sort(key=lambda r: (getattr(r, "order_index", 0) or 0, r.phase or 1))
    road_rows = [["Phase", "Milestone Title", "Target Skill", "Status"]]
    for r in roadmap_active[:8]:
        st_lbl = getattr(r, "progress_status", None) or ("completed" if r.completed else "not_started")
        road_rows.append([
            f"Phase {r.phase}",
            r.title,
            r.target_skill,
            st_lbl.replace("_", " ").title(),
        ])

    t_road = Table(road_rows, colWidths=[65, 255, 110, 90])
    t_road.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2D3748")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E0")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7FAFC")]),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(t_road)
    story.append(Spacer(1, 20))

    # Statutory Disclaimer
    legal_text = analysis.disclaimer or settings.DISCLAIMER_TEXT
    story.append(Paragraph(f"<b>INTERPRETATION & DISCLAIMER:</b> {legal_text}", disclaimer_style))

    doc.build(story)

    return FileResponse(
        pdf_path,
        media_type="application/pdf",
        filename=pdf_filename
    )

@router.get("")
@router.get("/")
async def list_reports(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    await ensure_tenant_rls(db, user.tenant_id)
    stmt = (
        select(Analysis, Job.title, Job.company)
        .join(Job, Analysis.job_id == Job.id)
        .where(Analysis.user_id == user.id, Analysis.tenant_id == user.tenant_id)
        .order_by(Analysis.created_at.desc())
        .limit(10)
    )
    res = await db.execute(stmt)
    rows = res.all()

    items = []
    for a, j_title, j_company in rows:
        items.append({
            "id": a.id,
            "report_id": a.id,
            "title": f"{j_title} Compatibility Dossier",
            "name": f"{j_title} Compatibility Dossier",
            "job_title": j_title,
            "company": j_company,
            "readiness_raw": a.readiness_raw,
            "partial": bool(a.partial),
            "scoring_version": a.scoring_version,
            "status": "ready",
            "created_at": a.created_at.strftime("%Y-%m-%d %H:%M") if a.created_at else "Today",
            "download_url": f"/api/v1/reports/{a.id}/pdf",
        })

    return items

@router.post("")
@router.post("/")
async def create_report(
    payload: Optional[dict] = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    await ensure_tenant_rls(db, user.tenant_id)
    target_id = (payload or {}).get("analysis_id")
    stmt = (
        select(Analysis, Job.title)
        .join(Job, Analysis.job_id == Job.id)
        .where(Analysis.user_id == user.id, Analysis.tenant_id == user.tenant_id)
    )
    if target_id:
        stmt = stmt.where(Analysis.id == target_id)
    else:
        stmt = stmt.order_by(Analysis.created_at.desc()).limit(1)
    row = (await db.execute(stmt)).first()
    if not row:
        raise HTTPException(
            status_code=404,
            detail="No completed analysis snapshot found for this user. Run an analysis before generating a report.",
        )
    analysis, j_title = row
    return {
        "id": analysis.id,
        "report_id": analysis.id,
        "title": f"{j_title} Compatibility Dossier",
        "name": f"{j_title} Compatibility Dossier",
        "job_title": j_title,
        "readiness_raw": analysis.readiness_raw,
        "partial": bool(analysis.partial),
        "status": "ready",
        "created_at": analysis.created_at.strftime("%Y-%m-%d %H:%M") if analysis.created_at else "Just now",
        "download_url": f"/api/v1/reports/{analysis.id}/pdf",
    }

@router.get("/{report_id}/download")
async def download_report_by_id(
    report_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Analysis).where(
        Analysis.id == report_id,
        Analysis.user_id == user.id,
        Analysis.tenant_id == user.tenant_id,
    )
    res = await db.execute(stmt)
    analysis = res.scalar_one_or_none()
    if not analysis:
        raise HTTPException(status_code=404, detail="Report not found")
    return await generate_pdf_report(analysis.id, user, db)

