import os
import re
import shutil
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple, Union
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text, or_
from sqlalchemy.orm import selectinload
from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.observability import record_upload_rejection
from app.core.pii import secure_delete_file, write_encrypted_file
from app.core.rate_limit import client_identity_key, rate_limiter
from app.core.rbac import require_permission
from app.models.models import User, Resume, CandidateProfile, CandidateSkill, AuditLog, Analysis, Job, TailoredResume
from app.services.profile_service import ensure_tenant_rls
from app.ml.extractor import (
    ExtractionError,
    extract_text_from_file,
    split_resume_sections,
    extract_skills_with_evidence,
)
from app.ml.taxonomy import taxonomy_service
from app.services.pipeline_service import match_and_analyze_resume
import structlog

logger = structlog.get_logger(__name__)
from app.schemas.schemas import (
    ResponseEnvelope,
    ResumeResponse,
    CandidateSkillSchema,
    SkillReviewRequest,
    ProficiencyUpdateRequest,
    BulkProficiencyRequest,
)

router = APIRouter(prefix="/resumes", tags=["Resumes"])

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MiB hard cap
ALLOWED_UPLOAD_EXTS = {".pdf", ".docx", ".txt", ".md"}


def _validate_upload_bytes(filename: str, raw_bytes: bytes) -> None:
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        record_upload_rejection("too_large")
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Uploaded resume exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB maximum limit.",
        )
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_UPLOAD_EXTS:
        record_upload_rejection("unsupported_extension")
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Unsupported resume file type. Allowed formats: PDF, DOCX, TXT, MD.",
        )
    if ext == ".pdf" and not raw_bytes.lstrip()[:5].startswith(b"%PDF-"):
        record_upload_rejection("magic_byte_mismatch_pdf")
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Uploaded .pdf file failed PDF magic-byte signature validation.",
        )
    if ext == ".docx" and not raw_bytes[:4].startswith(b"PK\x03\x04"):
        record_upload_rejection("magic_byte_mismatch_docx")
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Uploaded .docx file failed OOXML ZIP signature validation.",
        )
    if ext in (".txt", ".md") and b"\x00" in raw_bytes[:4096]:
        record_upload_rejection("binary_text_rejected")
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Uploaded text resume appears to contain binary NUL bytes.",
        )


@router.post("")
@router.post("/")
@router.post("/upload")
async def upload_resume(
    request: Request,
    file: Optional[UploadFile] = File(None),
    raw_text: Optional[str] = Form(None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    rate_limiter.check(
        client_identity_key(request, f"upload:{user.id}"),
        limit=30,
        window_seconds=60,
        bucket_name="resume_upload",
    )
    await ensure_tenant_rls(db, user.tenant_id)

    upload_dir = os.path.join(settings.BACKEND_DIR, "uploads")
    os.makedirs(upload_dir, exist_ok=True)

    filename = "pasted_resume.txt"
    stored_path = os.path.join(upload_dir, f"{uuid.uuid4()}_{filename}.enc")
    extracted_text = ""
    quality = 1.0

    if file:
        raw_name = os.path.basename(file.filename or "uploaded_resume") or "uploaded_resume"
        filename = re.sub(r"[^A-Za-z0-9._-]", "_", raw_name)[:180] or "uploaded_resume"
        raw_bytes = await file.read(MAX_UPLOAD_BYTES + 1)
        _validate_upload_bytes(filename, raw_bytes)
        temp_path = os.path.join(upload_dir, f"{uuid.uuid4()}_{filename}")
        stored_path = f"{temp_path}.enc"
        with open(temp_path, "wb") as buffer:
            buffer.write(raw_bytes)

        try:
            extracted_text, quality = extract_text_from_file(temp_path)
            write_encrypted_file(stored_path, raw_bytes)
        except ExtractionError as exc:
            secure_delete_file(temp_path)
            if not raw_text or not raw_text.strip():
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=str(exc),
                ) from exc
        finally:
            secure_delete_file(temp_path)

    if not extracted_text and raw_text:
        extracted_text = raw_text.strip()
        quality = 1.0
        write_encrypted_file(stored_path, extracted_text.encode("utf-8"))

    if not extracted_text:
        secure_delete_file(stored_path)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Resume content is empty. Upload a readable PDF, DOCX, or TXT/MD file or provide raw_text.",
        )

    # Segment sections and extract skills with evidence
    sections = split_resume_sections(extracted_text)
    skills_evidence = extract_skills_with_evidence(extracted_text, sections)

    resume_id = str(uuid.uuid4())
    resume = Resume(
        id=resume_id,
        tenant_id=user.tenant_id,
        user_id=user.id,
        filename=filename,
        file_path=stored_path,
        raw_text=extracted_text,
        parsed_sections=sections,
        extraction_quality=quality,
        created_at=datetime.now(timezone.utc),
    )
    db.add(resume)
    await db.flush()

    # Persist candidate skills
    candidate_skills_schemas = []
    for s in skills_evidence:
        skill_id = str(uuid.uuid4())
        c_skill = CandidateSkill(
            id=skill_id,
            tenant_id=user.tenant_id,
            resume_id=resume.id,
            user_id=user.id,
            skill_name=s["skill_name"],
            canonical_id=s["canonical_id"],
            section=s["section"],
            sentence_text=s["sentence_text"],
            span_start=s["span_start"],
            span_end=s["span_end"],
            extraction_method=s["extraction_method"],
            confidence=s["confidence"],
            explicit=s["explicit"],
            review_status=s["review_status"],
            self_proficiency=s["self_proficiency"],
        )
        db.add(c_skill)

        candidate_skills_schemas.append(
            CandidateSkillSchema(
                id=skill_id,
                skill_name=s["skill_name"],
                canonical_id=s["canonical_id"],
                section=s["section"],
                sentence_text=s["sentence_text"],
                confidence=s["confidence"],
                explicit=s["explicit"],
                review_status=s["review_status"],
                self_proficiency=s["self_proficiency"],
            )
        )
    await db.flush()

    # Record audit log
    audit = AuditLog(
        tenant_id=user.tenant_id,
        user_id=user.id,
        action="RESUME_UPLOAD",
        resource_type="resume",
        resource_id=resume.id,
    )
    db.add(audit)
    await db.execute(
        text("SELECT set_config('app.current_tenant', :tid, true)"),
        {"tid": str(user.tenant_id)},
    )
    from app.services.notification_service import create_notification

    await create_notification(
        db,
        user_id=user.id,
        tenant_id=user.tenant_id,
        notification_type="resume_parsed",
        title="Resume Parsed",
        message=f"Extracted {len(candidate_skills_schemas)} skills from '{resume.filename}'.",
        resource_type="resume",
        resource_id=resume.id,
        dedup_key=f"resume:{resume.id}:parsed",
        metadata={"href": "/skills", "skill_count": len(candidate_skills_schemas)},
    )
    await db.commit()

    # Automatically execute 10-Agent pipeline against real Data Kit jobs
    try:
        await match_and_analyze_resume(
            resume_id=resume.id,
            user_id=user.id,
            tenant_id=user.tenant_id,
            db=db,
        )
    except Exception as auto_err:
        logger.warning("auto_analysis_trigger_failed", resume_id=resume.id, error=str(auto_err))

    # Fetch gaps from the completed analysis to attach exact role targets
    stmt_gaps = select(Analysis).where(Analysis.user_id == user.id).options(selectinload(Analysis.gaps)).order_by(Analysis.created_at.desc()).limit(1)
    res_gaps = await db.execute(stmt_gaps)
    latest_an = res_gaps.scalars().first()
    gaps_map = {g.skill_name.lower(): g for g in (latest_an.gaps if latest_an else [])}

    skills_dump = []
    for s in candidate_skills_schemas:
        skill_lower = s.skill_name.lower()
        gap_record = gaps_map.get(skill_lower)
        req_val = round(gap_record.required_level * 100 if gap_record.required_level <= 1.0 else gap_record.required_level) if gap_record else 70
        is_crit = gap_record.is_critical if gap_record else (s.confidence >= 0.85)
        cat = taxonomy_service.skills.get(s.canonical_id or skill_lower, {}).get("category") or "Technical"

        skills_dump.append({
            "id": s.id,
            "skill_id": s.id,
            "name": s.skill_name,
            "skill": s.skill_name,
            "skill_name": s.skill_name,
            "evidence": s.sentence_text or f"Mentioned in {s.section} section",
            "sentence_text": s.sentence_text,
            "section": s.section or "Skills",
            "level": round(s.self_proficiency * 100 if (s.self_proficiency or 0.7) <= 1.0 else s.self_proficiency),
            "proficiency": round(s.self_proficiency * 100 if (s.self_proficiency or 0.7) <= 1.0 else s.self_proficiency),
            "category": cat,
            "criticality": "Critical" if is_crit else "High",
            "confidence": s.confidence,
            "canonical_id": s.canonical_id,
            "required": req_val,
            "target_level": req_val,
        })

    resp_dict = {
        "id": resume.id,
        "resume_id": resume.id,
        "filename": resume.filename,
        "status": "parsed",
        "extraction_quality": resume.extraction_quality,
        "created_at": resume.created_at.isoformat() if resume.created_at else "",
        "skill_count": len(skills_dump),
        "skills": skills_dump,
        "parsed_sections": sections,
    }
    return {"data": resp_dict, **resp_dict}

@router.get("")
@router.get("/")
async def list_resumes(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
) -> List[Dict[str, Any]]:
    # Get user's latest analysis for real dynamic readiness score and requirement targets
    stmt_analysis = (
        select(Analysis)
        .where(Analysis.user_id == user.id, Analysis.tenant_id == user.tenant_id)
        .options(selectinload(Analysis.gaps))
        .order_by(Analysis.created_at.desc())
        .limit(1)
    )
    res_analysis = await db.execute(stmt_analysis)
    latest_analysis = res_analysis.scalars().first()
    overall_readiness = round(latest_analysis.readiness_raw or 0.0) if latest_analysis else 0
    gaps_map = {g.skill_name.lower(): g for g in (latest_analysis.gaps if latest_analysis else [])}

    stmt = (
        select(Resume)
        .where(Resume.user_id == user.id, Resume.tenant_id == user.tenant_id)
        .options(selectinload(Resume.skills))
        .order_by(Resume.created_at.desc())
    )
    res = await db.execute(stmt)
    resumes = res.scalars().all()

    items = []
    for r in resumes:
        skill_items = []
        for s in r.skills:
            skill_lower = s.skill_name.lower()
            gap_record = gaps_map.get(skill_lower)
            req_val = round(gap_record.required_level * 100 if gap_record.required_level <= 1.0 else gap_record.required_level) if gap_record else 70
            is_crit = gap_record.is_critical if gap_record else (s.confidence >= 0.85)
            cat = taxonomy_service.skills.get(s.canonical_id or skill_lower, {}).get("category") or "Languages" if skill_lower in ["python", "javascript", "java", "sql", "html5", "css3", "typescript", "c++", "c#", "go", "rust"] else "Technical"

            skill_items.append({
                "id": s.id,
                "skill_id": s.id,
                "name": s.skill_name,
                "skill": s.skill_name,
                "skill_name": s.skill_name,
                "evidence": s.sentence_text or f"Found in {s.section} section",
                "sentence_text": s.sentence_text,
                "section": s.section or "Skills",
                "level": round(s.self_proficiency * 100 if s.self_proficiency <= 1.0 else s.self_proficiency),
                "proficiency": round(s.self_proficiency * 100 if s.self_proficiency <= 1.0 else s.self_proficiency),
                "category": cat,
                "criticality": "Critical" if is_crit else "High",
                "confidence": s.confidence,
                "required": req_val,
                "target_level": req_val,
            })

        sections = r.parsed_sections or {}
        edu_val = sections.get("education") or []
        exp_val = sections.get("experience") or []
        proj_val = sections.get("projects") or []

        def _fmt_section(val: Any, default_label: str) -> List[str]:
            if isinstance(val, str) and val.strip():
                return [val.strip()]
            if isinstance(val, list) and val:
                return [str(v).strip() for v in val if str(v).strip()]
            return [default_label]

        items.append({
            "id": r.id,
            "resume_id": r.id,
            "filename": r.filename,
            "status": "parsed",
            "skill_count": len(skill_items),
            "skills": skill_items,
            "education": _fmt_section(edu_val, "Education credentials extracted from resume"),
            "experience": _fmt_section(exp_val, "Professional experience extracted from resume"),
            "projects": _fmt_section(proj_val, "Technical projects extracted from resume"),
            "overall_readiness": overall_readiness,
        })

    # Return real user resumes or empty list if no resumes uploaded yet (Zero placeholder data)
    return items


def _serialize_tailored(tr: TailoredResume) -> Dict[str, Any]:
    return {
        "id": tr.id,
        "source_resume_id": tr.source_resume_id,
        "job_id": tr.job_id,
        "target_job_title": tr.target_job_title,
        "target_company": tr.target_company,
        "tailored_summary": tr.tailored_summary,
        "highlighted_skills": tr.highlighted_skills or [],
        "matched_keywords": tr.highlighted_skills or [],
        "missing_skills": tr.missing_skills or [],
        "missing_keywords_addressed": tr.missing_skills or [],
        "tailored_bullets": tr.tailored_bullets or [],
        "ai_assisted_notes": tr.ai_assisted_notes or [],
        "edited_markdown": tr.edited_markdown,
        "markdown_content": tr.edited_markdown,
        "version": tr.version,
        "ats_score_before": None,
        "ats_score_after": None,
        "factuality_policy": "grounded_in_source_resume_no_fabricated_metrics",
        "created_at": tr.created_at.isoformat() if tr.created_at else None,
        "updated_at": tr.updated_at.isoformat() if tr.updated_at else None,
    }


@router.get("/tailored")
async def list_tailored_resumes(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> List[Dict[str, Any]]:
    """List candidate's persisted tailored resume drafts without modifying source resumes."""
    await ensure_tenant_rls(db, user.tenant_id)
    stmt = (
        select(TailoredResume)
        .where(TailoredResume.tenant_id == user.tenant_id, TailoredResume.user_id == user.id)
        .order_by(TailoredResume.updated_at.desc())
        .limit(20)
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [_serialize_tailored(r) for r in rows]


@router.patch("/tailored/{tailored_id}")
async def update_tailored_resume(
    tailored_id: str,
    payload: Dict[str, Any],
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Allow candidate to review and edit generated tailored markdown cleanly."""
    await ensure_tenant_rls(db, user.tenant_id)
    tr = (
        await db.execute(
            select(TailoredResume).where(
                TailoredResume.id == tailored_id,
                TailoredResume.tenant_id == user.tenant_id,
                TailoredResume.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not tr:
        raise HTTPException(status_code=404, detail="Tailored resume draft not found")

    if payload.get("edited_markdown") is not None:
        md = str(payload["edited_markdown"]).strip()
        if not md:
            raise HTTPException(status_code=422, detail="Tailored markdown cannot be empty")
        tr.edited_markdown = md
    if payload.get("tailored_summary") is not None:
        tr.tailored_summary = str(payload["tailored_summary"]).strip() or tr.tailored_summary
    tr.updated_at = datetime.now(timezone.utc)
    await db.flush()
    out = _serialize_tailored(tr)
    await ensure_tenant_rls(db, user.tenant_id)
    await db.commit()
    return out


@router.get("/tailored/{tailored_id}/download")
async def download_saved_tailored_resume(
    tailored_id: str,
    fmt: str = "md",
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from fastapi.responses import Response

    await ensure_tenant_rls(db, user.tenant_id)
    tr = (
        await db.execute(
            select(TailoredResume).where(
                TailoredResume.id == tailored_id,
                TailoredResume.tenant_id == user.tenant_id,
                TailoredResume.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    if not tr:
        raise HTTPException(status_code=404, detail="Tailored resume draft not found")

    safe_title = re.sub(r"[^a-zA-Z0-9_-]+", "_", tr.target_job_title.lower()).strip("_") or "resume"
    ext = "txt" if fmt.lower() == "txt" else "md"
    media = "text/plain" if ext == "txt" else "text/markdown"
    return Response(
        content=tr.edited_markdown.encode("utf-8"),
        media_type=media,
        headers={"Content-Disposition": f"attachment; filename=tailored_{safe_title[:50]}.{ext}"},
    )


@router.post("/tailor")
async def tailor_resume(
    payload: Dict[str, Any],
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """Generate a fact-preserving tailored resume draft from user's real Resume without inventing metrics."""
    await ensure_tenant_rls(db, user.tenant_id)

    profile = (
        await db.execute(
            select(CandidateProfile).where(
                CandidateProfile.tenant_id == user.tenant_id,
                CandidateProfile.user_id == user.id,
            )
        )
    ).scalar_one_or_none()

    requested_rid = payload.get("resume_id") or (profile.selected_resume_id if profile else None)
    stmt_r = (
        select(Resume)
        .where(Resume.user_id == user.id, Resume.tenant_id == user.tenant_id)
        .options(selectinload(Resume.skills))
    )
    if requested_rid:
        stmt_r = stmt_r.where(Resume.id == str(requested_rid))
    else:
        stmt_r = stmt_r.order_by(Resume.created_at.desc()).limit(1)
    resume = (await db.execute(stmt_r)).scalars().first()
    if not resume:
        raise HTTPException(
            status_code=404,
            detail="No source resume found. Upload a resume before tailoring.",
        )

    target_job: Optional[Job] = None
    if payload.get("job_id"):
        target_job = (
            await db.execute(
                select(Job)
                .where(
                    Job.id == str(payload["job_id"]),
                    (Job.tenant_id == user.tenant_id) | (Job.is_public.is_(True) & Job.tenant_id.is_(None)),
                )
                .options(selectinload(Job.requirements))
            )
        ).scalar_one_or_none()
        if not target_job:
            raise HTTPException(status_code=404, detail="Target job not found")

    target_title = str(
        payload.get("target_job_title")
        or (target_job.title if target_job else None)
        or (profile.target_role if profile else None)
        or "Target Engineering Role"
    ).strip()
    target_company = str(
        payload.get("target_company")
        or (target_job.company if target_job else None)
        or ""
    ).strip() or None

    # Resolve target required skills strictly from Job, pasted JD, or provided skills
    target_reqs: List[str] = []
    if target_job and target_job.requirements:
        target_reqs = [r.skill_name for r in target_job.requirements]
    elif payload.get("target_job_description"):
        target_reqs = [
            r["skill_name"]
            for r in taxonomy_service.extract_job_requirements(str(payload["target_job_description"]))
        ]
    elif payload.get("target_required_skills"):
        target_reqs = [str(s).strip() for s in payload["target_required_skills"] if str(s).strip()]

    # Collect candidate's factual skills from real Resume + confirmed profile skills
    cand_cids: Dict[str, str] = {}
    evidence_sentences: List[Tuple[str, str]] = []
    for cs in resume.skills or []:
        if cs.review_status == "rejected":
            continue
        norm = taxonomy_service.normalize_skill(cs.canonical_id or cs.skill_name)
        cid = norm[0] if norm else (cs.canonical_id or cs.skill_name).strip().lower()
        name = norm[1] if norm else cs.skill_name
        cand_cids[cid] = name
        if cs.sentence_text and cs.sentence_text.strip():
            evidence_sentences.append((cid, cs.sentence_text.strip()))

    if profile:
        for ps in profile.user_confirmed_skills or []:
            raw_n = str(ps.get("skill_name") or "").strip()
            if not raw_n:
                continue
            norm = taxonomy_service.normalize_skill(raw_n)
            cid = norm[0] if norm else raw_n.lower()
            cand_cids[cid] = norm[1] if norm else raw_n

    # Highlight factual matched requirements vs missing gaps
    req_cids: List[Tuple[str, str]] = []
    for raw_req in target_reqs:
        norm = taxonomy_service.normalize_skill(raw_req)
        cid = norm[0] if norm else raw_req.lower()
        req_cids.append((cid, norm[1] if norm else raw_req))

    highlighted_skills: List[str] = [disp for cid, disp in req_cids if cid in cand_cids]
    missing_skills: List[str] = [disp for cid, disp in req_cids if cid not in cand_cids]
    req_cid_set = {cid for cid, _ in req_cids}

    # Include remaining candidate skills after job-aligned ones
    remaining_cand = [disp for cid, disp in cand_cids.items() if cid not in req_cid_set]
    ordered_skills = highlighted_skills + remaining_cand[:10]

    # Build grounded bullets ONLY from real evidence sentences or parsed resume lines (zero fabricated numbers!)
    factual_bullets: List[str] = []
    seen_b: set[str] = set()
    # Prioritize evidence sentences that touch matched target requirements
    sorted_ev = sorted(
        evidence_sentences,
        key=lambda pair: (0 if pair[0] in req_cid_set else 1),
    )
    for _cid, sent in sorted_ev:
        cleaned = re.sub(r"\s+", " ", sent).strip()
        if len(cleaned) >= 12 and cleaned not in seen_b:
            seen_b.add(cleaned)
            factual_bullets.append(cleaned)
        if len(factual_bullets) >= 6:
            break

    if not factual_bullets:
        exp_text = (resume.parsed_sections or {}).get("experience") or resume.raw_text or ""
        for line in exp_text.splitlines():
            ln = re.sub(r"^[-*•\u2022\s]+", "", line).strip()
            if len(ln) >= 20 and ln not in seen_b:
                seen_b.add(ln)
                factual_bullets.append(ln[:240])
            if len(factual_bullets) >= 5:
                break

    candidate_name = (
        str(payload.get("candidate_name") or "").strip()
        or (profile.display_name if profile and profile.display_name else None)
        or user.email.split("@")[0].title()
    )
    summary_parts = [f"Candidate: {candidate_name} targeting {target_title}"]
    if target_company:
        summary_parts[0] += f" at {target_company}"
    if highlighted_skills:
        summary_parts.append(f"Demonstrated alignment in: {', '.join(highlighted_skills[:6])}.")
    else:
        summary_parts.append(f"Documented resume capabilities: {', '.join(ordered_skills[:6])}.")
    tailored_summary = " ".join(summary_parts)

    ai_notes = [
        "Fact-preservation active: bullets are grounded strictly in your uploaded source resume; no accomplishments or percentages were invented.",
    ]
    if missing_skills:
        ai_notes.append(
            f"Target role gaps not currently evidenced on your resume: {', '.join(missing_skills)}. Only add these after completing verifiable hands-on work."
        )
    ai_notes.append("Review and edit bullet phrasing below to add verified, factual outcomes from your own projects.")

    md_lines = [
        f"# {candidate_name} — Tailored Draft for {target_title}" + (f" ({target_company})" if target_company else ""),
        "",
        f"## Professional Focus",
        tailored_summary,
        "",
        "## Prioritized Evidence-Backed Skills",
        "- " + (", ".join(ordered_skills) if ordered_skills else "No skills extracted yet"),
        "",
        "## Source-Grounded Experience Highlights",
    ]
    for b in factual_bullets:
        md_lines.append(f"- {b}")
    if missing_skills:
        md_lines.extend(["", "## Unaddressed Target Gaps (Needs New Evidence Before Claiming)", "- " + ", ".join(missing_skills)])
    edited_md = "\n".join(md_lines)

    existing_ver_stmt = select(TailoredResume.version).where(
        TailoredResume.tenant_id == user.tenant_id,
        TailoredResume.user_id == user.id,
        TailoredResume.source_resume_id == resume.id,
    )
    prev_vers = [int(v) for v in (await db.execute(existing_ver_stmt)).scalars().all() if v is not None]
    next_ver = max(prev_vers, default=0) + 1

    tr = TailoredResume(
        tenant_id=user.tenant_id,
        user_id=user.id,
        source_resume_id=resume.id,
        job_id=target_job.id if target_job else None,
        target_job_title=target_title,
        target_company=target_company,
        tailored_summary=tailored_summary,
        highlighted_skills=highlighted_skills or ordered_skills,
        missing_skills=missing_skills,
        tailored_bullets=factual_bullets,
        ai_assisted_notes=ai_notes,
        edited_markdown=edited_md,
        version=next_ver,
    )
    db.add(tr)
    await db.flush()
    db.add(
        AuditLog(
            tenant_id=user.tenant_id,
            user_id=user.id,
            action="TAILORED_RESUME_DRAFT_CREATED",
            resource_type="tailored_resume",
            resource_id=tr.id,
        )
    )
    res_payload = _serialize_tailored(tr)
    res_payload["candidate_name"] = candidate_name
    res_payload["source_filename"] = resume.filename
    await ensure_tenant_rls(db, user.tenant_id)
    await db.commit()
    return res_payload


@router.post("/download-tailored")
async def download_tailored_resume(
    payload: Dict[str, Any],
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from fastapi.responses import Response

    await ensure_tenant_rls(db, user.tenant_id)
    tailored_id = payload.get("tailored_id")
    if tailored_id:
        tr = (
            await db.execute(
                select(TailoredResume).where(
                    TailoredResume.id == str(tailored_id),
                    TailoredResume.tenant_id == user.tenant_id,
                    TailoredResume.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if not tr:
            raise HTTPException(status_code=404, detail="Tailored resume draft not found")
        content_txt = str(payload.get("edited_markdown") or tr.edited_markdown)
        title = tr.target_job_title
    else:
        resume_id = payload.get("resume_id")
        if resume_id:
            own_res = await db.execute(
                select(Resume.id).where(
                    Resume.id == str(resume_id),
                    Resume.user_id == user.id,
                    Resume.tenant_id == user.tenant_id,
                )
            )
            if not own_res.scalar_one_or_none():
                raise HTTPException(status_code=404, detail="Resume not found")
        title = str(payload.get("target_job_title") or "resume")
        content_txt = str(payload.get("edited_markdown") or payload.get("markdown_content") or "").strip()
        if not content_txt:
            bullets = payload.get("tailored_bullets") or []
            bullets_text = "\n".join(f"- {b}" for b in bullets)
            content_txt = (
                f"SKILLORA FACT-PRESERVING TAILORED DRAFT\n"
                f"Target Role: {title}\n\n"
                f"Aligned Skills: {', '.join(payload.get('matched_keywords') or [])}\n\n"
                f"Source-Grounded Highlights:\n{bullets_text}\n"
            )

    safe_title = re.sub(r"[^a-zA-Z0-9_-]+", "_", title.lower()).strip("_") or "resume"
    return Response(
        content=content_txt.encode("utf-8"),
        media_type="text/markdown",
        headers={"Content-Disposition": f"attachment; filename=tailored_{safe_title[:55]}.md"},
    )

@router.get("/{resume_id}")
async def get_resume(
    resume_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = (
        select(Resume)
        .where(
            Resume.id == resume_id,
            Resume.user_id == user.id,
            Resume.tenant_id == user.tenant_id,
        )
        .options(selectinload(Resume.skills))
    )
    res = await db.execute(stmt)
    r = res.scalar_one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Resume not found")

    skills_list = [
        {
            "id": s.id,
            "name": s.skill_name,
            "skill": s.skill_name,
            "canonical_id": s.canonical_id,
            "section": s.section,
            "sentence_text": s.sentence_text,
            "confidence": s.confidence,
            "explicit": s.explicit,
            "review_status": s.review_status,
            "level": round(s.self_proficiency),
            "self_proficiency": s.self_proficiency,
        }
        for s in r.skills
    ]

    out = {
        "id": r.id,
        "resume_id": r.id,
        "filename": r.filename,
        "status": "parsed",
        "extraction_quality": r.extraction_quality,
        "created_at": r.created_at.isoformat() if r.created_at else "",
        "sections": list((r.parsed_sections or {}).keys()) or ["Experience", "Projects", "Education", "Skills"],
        "skills": skills_list,
        "skill_count": len(skills_list),
    }
    return {"data": out, **out}

@router.patch("/{resume_id}/skills/{skill_id}/review")
async def review_skill(
    resume_id: str,
    skill_id: str,
    req: SkillReviewRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(CandidateSkill).where(
        CandidateSkill.id == skill_id,
        CandidateSkill.resume_id == resume_id,
        CandidateSkill.user_id == user.id,
        CandidateSkill.tenant_id == user.tenant_id,
    )
    res = await db.execute(stmt)
    skill = res.scalar_one_or_none()
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")

    skill.review_status = req.status
    if req.corrected_skill_id:
        skill.canonical_id = req.corrected_skill_id
    from app.services.longitudinal_service import record_skill_history_event

    await record_skill_history_event(
        db,
        tenant_id=user.tenant_id,
        user_id=user.id,
        skill_name=skill.skill_name,
        canonical_skill_id=skill.canonical_id,
        event_type=f"skill_{req.status}",
        source_type="user_claim" if req.status == "confirmed" else "resume_evidence",
        source_id=skill.id,
        proficiency_value=skill.self_proficiency,
        details={"resume_id": resume_id},
    )
    await db.commit()
    out = {"skill_id": skill.id, "review_status": skill.review_status}
    return {"data": out, **out}

@router.patch("/{resume_id}/skills/{skill_id}/proficiency")
async def update_proficiency(
    resume_id: str,
    skill_id: str,
    req: ProficiencyUpdateRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(CandidateSkill).where(
        CandidateSkill.resume_id == resume_id,
        CandidateSkill.user_id == user.id,
        CandidateSkill.tenant_id == user.tenant_id,
        or_(
            CandidateSkill.id == skill_id,
            CandidateSkill.skill_name.ilike(skill_id),
            CandidateSkill.canonical_id == skill_id,
        ),
    )
    res = await db.execute(stmt)
    skill = res.scalars().first()
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")

    # Get current readiness before update to calculate delta
    stmt_cur = select(Analysis).where(Analysis.user_id == user.id).order_by(Analysis.created_at.desc()).limit(1)
    res_cur = await db.execute(stmt_cur)
    cur_analysis = res_cur.scalars().first()
    old_readiness = cur_analysis.readiness_raw if cur_analysis else 0.0

    skill.self_proficiency = float(req.proficiency)
    from app.services.longitudinal_service import record_skill_history_event

    await record_skill_history_event(
        db,
        tenant_id=user.tenant_id,
        user_id=user.id,
        skill_name=skill.skill_name,
        canonical_skill_id=skill.canonical_id,
        event_type="proficiency_updated",
        source_type="user_claim",
        source_id=skill.id,
        proficiency_value=skill.self_proficiency,
        details={"resume_id": resume_id},
    )
    await db.commit()

    readiness_delta = 0
    new_readiness = round(old_readiness)
    try:
        new_analysis = await match_and_analyze_resume(resume_id, user.id, user.tenant_id, db)
        if new_analysis:
            new_readiness = round(new_analysis.readiness_raw or 0.0)
            readiness_delta = round((new_analysis.readiness_raw or 0.0) - old_readiness)
            await db.commit()
    except Exception as exc:
        logger.warning("reanalysis_proficiency_update_failed", error=str(exc))

    out = {
        "resume_id": resume_id,
        "skill_id": skill.id,
        "proficiency": skill.self_proficiency,
        "self_proficiency": skill.self_proficiency,
        "version": 1,
        "readiness_delta": readiness_delta,
        "overall_readiness": new_readiness,
        "new_readiness": new_readiness,
        "baseline_readiness": round(old_readiness),
    }
    return {"data": out, **out}

@router.put("/{resume_id}/proficiencies")
async def bulk_update_proficiencies(
    resume_id: str,
    req: BulkProficiencyRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(CandidateSkill).where(
        CandidateSkill.resume_id == resume_id,
        CandidateSkill.user_id == user.id,
        CandidateSkill.tenant_id == user.tenant_id,
    )
    res = await db.execute(stmt)
    skills = res.scalars().all()

    # Get current readiness before update to calculate delta
    stmt_cur = select(Analysis).where(Analysis.user_id == user.id).order_by(Analysis.created_at.desc()).limit(1)
    res_cur = await db.execute(stmt_cur)
    cur_analysis = res_cur.scalars().first()
    old_readiness = cur_analysis.readiness_raw if cur_analysis else 0.0

    # Normalize req.proficiencies into a dict of {skill_id_or_name: proficiency_value}
    prof_map = {}
    if isinstance(req.proficiencies, list):
        for item in req.proficiencies:
            if isinstance(item, dict):
                p_val = item.get("proficiency", item.get("level", 50))
                if "skill_id" in item:
                    prof_map[str(item["skill_id"])] = float(p_val)
                if "id" in item:
                    prof_map[str(item["id"])] = float(p_val)
                if "name" in item:
                    prof_map[str(item["name"])] = float(p_val)
                if "skill_name" in item:
                    prof_map[str(item["skill_name"])] = float(p_val)
    elif isinstance(req.proficiencies, dict):
        for k, v in req.proficiencies.items():
            try:
                prof_map[str(k)] = float(v)
            except (ValueError, TypeError):
                pass

    updated = 0
    for s in skills:
        val = None
        if s.id in prof_map:
            val = prof_map[s.id]
        elif s.skill_name in prof_map:
            val = prof_map[s.skill_name]
        elif s.canonical_id in prof_map:
            val = prof_map[s.canonical_id]

        if val is not None:
            s.self_proficiency = float(val)
            updated += 1

    await db.commit()

    readiness_delta = 0
    new_readiness = round(old_readiness)
    try:
        new_analysis = await match_and_analyze_resume(resume_id, user.id, user.tenant_id, db)
        if new_analysis:
            new_readiness = round(new_analysis.readiness_raw or 0.0)
            readiness_delta = round((new_analysis.readiness_raw or 0.0) - old_readiness)
            await db.commit()
    except Exception as exc:
        logger.warning("reanalysis_bulk_proficiency_update_failed", error=str(exc))

    out = {
        "saved": True,
        "updated": updated,
        "updated_count": updated,
        "readiness_delta": readiness_delta,
        "overall_readiness": new_readiness,
        "new_readiness": new_readiness,
        "baseline_readiness": round(old_readiness),
    }
    return {"data": out, **out}

@router.delete("/{resume_id}", response_model=ResponseEnvelope[dict])
async def delete_resume(
    resume_id: str,
    user: User = Depends(require_permission("resumes", "delete")),
    db: AsyncSession = Depends(get_db)
):
    stmt = select(Resume).where(
        Resume.id == resume_id,
        Resume.user_id == user.id,
        Resume.tenant_id == user.tenant_id
    )
    res = await db.execute(stmt)
    resume = res.scalar_one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    file_path_to_remove = resume.file_path
    # Delete candidate skills associated with resume
    await db.execute(
        CandidateSkill.__table__.delete().where(CandidateSkill.resume_id == resume_id)
    )
    await db.delete(resume)

    audit = AuditLog(
        tenant_id=user.tenant_id,
        user_id=user.id,
        action="RESUME_DELETE",
        resource_type="resume",
        resource_id=resume_id,
    )
    db.add(audit)
    await db.commit()
    secure_delete_file(file_path_to_remove)

    return ResponseEnvelope(data={"message": f"Resume {resume_id} and its associated skills deleted successfully"})
