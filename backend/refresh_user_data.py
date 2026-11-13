import asyncio
import os
from sqlalchemy import text, select
from sqlalchemy.orm import selectinload
from app.core.database import AsyncSessionLocal
from app.models.models import Resume, CandidateSkill, Analysis, SkillGap, RoadmapItem, AgentRunEvent
from app.ml.extractor import extract_text_from_file, split_resume_sections, extract_skills_with_evidence
from app.services.pipeline_service import match_and_analyze_resume

async def refresh():
    async with AsyncSessionLocal() as session:
        tid = '62385705-7c80-4fe3-b741-9f64d2673cc2'
        await session.execute(text("SELECT set_config('app.current_tenant', :tid, false)"), {'tid': tid})

        # Fetch all resumes for user
        stmt_res = select(Resume).order_by(Resume.created_at.desc())
        res_r = await session.execute(stmt_res)
        resumes = res_r.scalars().all()
        print(f"Found {len(resumes)} resumes for tenant {tid}")

        for resume in resumes:
            if not resume.file_path or not os.path.exists(resume.file_path):
                continue

            raw_text, quality = extract_text_from_file(resume.file_path)
            sections = split_resume_sections(raw_text)
            new_skills = extract_skills_with_evidence(raw_text, sections)

            # Delete old candidate skills for this resume
            await session.execute(
                text("DELETE FROM candidate_skills WHERE resume_id = :rid"),
                {"rid": resume.id}
            )

            # Insert freshly extracted skills
            for s in new_skills:
                import uuid
                cs = CandidateSkill(
                    id=str(uuid.uuid4()),
                    tenant_id=tid,
                    resume_id=resume.id,
                    user_id=resume.user_id,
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
                session.add(cs)

            resume.raw_text = raw_text
            resume.parsed_sections = sections
            resume.extraction_quality = quality

        await session.commit()
        print("Candidate skills updated cleanly!")

        # Run fresh analysis on latest resume
        if resumes:
            latest_resume = resumes[0]
            print(f"Re-running 10-Agent pipeline for resume {latest_resume.id} ({latest_resume.filename})...")
            analysis = await match_and_analyze_resume(
                resume_id=latest_resume.id,
                user_id=latest_resume.user_id,
                tenant_id=tid,
                db=session,
            )
            if analysis:
                print(f"Analysis completed! Readiness: {analysis.readiness_raw}%, gaps: {len(analysis.gaps) if analysis.gaps else 'N/A'}")

if __name__ == '__main__':
    asyncio.run(refresh())

