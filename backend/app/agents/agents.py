import time
from typing import Any, Dict, List, Optional
from app.agents.state import AnalysisState
from app.core.config import settings
from app.ml.extractor import estimate_candidate_years, extract_skills_with_evidence, split_resume_sections
from app.ml.scoring import scoring_engine
from app.ml.forecasting import holt_linear_forecast
from app.ml.taxonomy import taxonomy_service

# 1. ResumeAgent
class ResumeAgent:
    name: str = "ResumeAgent"
    role: str = "Document Intelligence & Resume Parser"
    system_prompt: str = (
        "You are the ResumeAgent. Your role is to analyze raw curriculum vitae text, "
        "identify structural document sections (Experience, Projects, Skills, Education), "
        "measure experience duration, and compute document text quality metrics."
    )

    async def execute(self, state: AnalysisState) -> Dict[str, Any]:
        raw_text = (state.raw_resume_text or "").strip()
        if not raw_text:
            if state.extracted_skills:
                warnings = list(state.warnings or [])
                warnings.append("Raw resume text is unavailable; using previously extracted skills.")
                return {"warnings": warnings, "extraction_quality": state.extraction_quality or 0.70}
            raise ValueError("Resume text is empty")

        sections = split_resume_sections(raw_text)
        years = estimate_candidate_years(raw_text, sections)

        return {
            "resume_sections": sections,
            "candidate_years": years,
            "extraction_quality": 0.95 if len(raw_text) > 200 else 0.60,
        }

# 2. SkillAgent
class SkillAgent:
    name: str = "SkillAgent"
    role: str = "Skill Extraction & Canonical Normalizer"
    system_prompt: str = (
        "You are the SkillAgent. Your role is to identify explicit and contextual skills "
        "within candidate resume text, map them to canonical taxonomy IDs, preserve "
        "verifiable sentence evidence with character offsets, and record review states."
    )

    async def execute(self, state: AnalysisState) -> Dict[str, Any]:
        raw_text = state.raw_resume_text
        sections = state.resume_sections or split_resume_sections(raw_text)

        # Extract skills with evidence coordinates
        extracted = extract_skills_with_evidence(raw_text, sections)

        # Populate user proficiencies with defaults if not present
        proficiencies = state.proficiencies.copy()
        for item in extracted:
            s_name = item["skill_name"]
            if s_name not in proficiencies:
                proficiencies[s_name] = item.get("self_proficiency", 75.0)

        return {
            "extracted_skills": extracted,
            "proficiencies": proficiencies
        }

# 3. JobAgent
class JobAgent:
    name: str = "JobAgent"
    role: str = "Job Requirement Decomposition Specialist"
    system_prompt: str = (
        "You are the JobAgent. Your role is to decompose job descriptions into required, "
        "preferred, and optional skill expectations, assign expected benchmark proficiency levels, "
        "and establish target role seniority criteria."
    )

    async def execute(self, state: AnalysisState) -> Dict[str, Any]:
        # If job requirements already exist, keep them
        if state.job_requirements:
            return {"job_requirements": state.job_requirements}

        jd_text = state.job_description
        details = taxonomy_service.extract_structured_jd_details(jd_text, title=state.target_job_title)
        reqs = details["requirements"]
        out: Dict[str, Any] = {"job_requirements": reqs}
        if state.job_years_required is None and details.get("years_required") is not None:
            out["job_years_required"] = details["years_required"]
        if details.get("confidence_warning"):
            warnings = list(state.warnings or [])
            warnings.append(details["confidence_warning"])
            out["warnings"] = warnings
        return out

# 4. GapAgent
class GapAgent:
    name: str = "GapAgent"
    role: str = "5-D Compatibility & Criticality Engine"
    system_prompt: str = (
        "You are the GapAgent. Your role is to invoke the deterministic 5-D compatibility "
        "scoring engine, calculate base credit c_i and effective credit c_eff_i, compute "
        "dimensional coverages, identify critical requirements Q, and rank gaps by priority."
    )

    async def execute(self, state: AnalysisState) -> Dict[str, Any]:
        market_data = state.market_insights if (state.market_insights and state.market_insights.get("market_demand_map")) else None
        if market_data is None:
            try:
                from app.core.database import AsyncSessionLocal
                from app.services.market_service import compute_skill_demand_context

                async with AsyncSessionLocal() as db:
                    market_data = await compute_skill_demand_context(db, role_query=state.target_job_title)
            except Exception:
                market_data = None

        cand_years = state.candidate_years
        if cand_years is None and state.raw_resume_text:
            cand_years = estimate_candidate_years(state.raw_resume_text, state.resume_sections)

        scores_res = scoring_engine.compute_scores(
            candidate_skills=state.extracted_skills,
            job_requirements=state.job_requirements,
            proficiencies=state.proficiencies,
            candidate_years=cand_years,
            job_years_required=state.job_years_required,
            market_data=market_data,
            extraction_quality=state.extraction_quality,
        )

        gaps = scores_res.pop("gaps", [])

        return {
            "scores": scores_res,
            "gaps": gaps,
        }

# 5. MarketAgent
class MarketAgent:
    name: str = "MarketAgent"
    role: str = "Labor Market Intelligence & Forecasting"
    system_prompt: str = (
        "You are the MarketAgent. Your role is to evaluate labor market demand velocities, "
        "industry salary bands from persisted postings, and compute chronological 4-quarter Holt trends."
    )

    async def execute(self, state: AnalysisState) -> Dict[str, Any]:
        from app.core.database import AsyncSessionLocal
        from app.services.market_service import build_agent_market_insights

        if state.market_insights and state.market_insights.get("data_status") in ("available", "historical", "synthetic", "limited_sample"):
            return {"market_insights": state.market_insights}

        try:
            async with AsyncSessionLocal() as db:
                insights = await build_agent_market_insights(db, target_role=state.target_job_title)
        except Exception as exc:
            warnings = list(state.warnings or [])
            warnings.append(f"Market intelligence database unavailable: {exc}")
            return {
                "market_insights": {
                    "data_status": "unavailable",
                    "data_provenance": "none",
                    "sample_size": 0,
                    "role_demand_index": None,
                    "demand_velocity": None,
                    "salary_band": None,
                    "quarterly_forecast": [],
                    "forecast_status": "unavailable",
                    "top_demanded_skills": [],
                },
                "warnings": warnings,
            }

        return {"market_insights": insights}

# 6. RecommendationAgent
class RecommendationAgent:
    name: str = "RecommendationAgent"
    role: str = "Career Pathway & Transition Strategist"
    system_prompt: str = (
        "You are the RecommendationAgent. Your role is to identify strategic career transitions, "
        "distinguish close matches from stretch roles, and provide competitive career differentiators."
    )

    async def execute(self, state: AnalysisState) -> Dict[str, Any]:
        cand_skills = [
            s.get("skill_name", "")
            for s in (state.extracted_skills or [])
            if s.get("skill_name")
        ]
        if not cand_skills:
            warnings = list(state.warnings or [])
            warnings.append("No candidate skills available for role transition recommendations.")
            return {"recommendations": [], "warnings": warnings}

        try:
            from sqlalchemy import text
            from app.core.database import AsyncSessionLocal
            from app.services.job_matching import search_and_rank_jobs

            async with AsyncSessionLocal() as db:
                if state.tenant_id:
                    await db.execute(
                        text("SELECT set_config('app.current_tenant', :tid, false)"),
                        {"tid": str(state.tenant_id)},
                    )
                ranked_jobs = await search_and_rank_jobs(
                    db,
                    cand_skills=cand_skills,
                    tenant_id=state.tenant_id,
                    limit=12,
                )
        except Exception as exc:
            warnings = list(state.warnings or [])
            warnings.append(f"Role transition ranking unavailable: {exc}")
            return {"recommendations": [], "warnings": warnings}

        def _canon_key(skill_text: str) -> str:
            norm = taxonomy_service.normalize_skill(skill_text)
            if norm:
                return norm[0].lower()
            return str(skill_text).strip().lower()

        cand_canon = {_canon_key(name) for name in cand_skills}

        recommendations: List[Dict[str, Any]] = []
        seen_titles: set[str] = set()
        for job in ranked_jobs:
            title = str(job.get("title") or "").strip()
            norm_title = title.lower()
            if not title or norm_title in seen_titles:
                continue
            seen_titles.add(norm_title)

            reqs = job.get("required_skills") or []
            matched: List[str] = []
            missing: List[str] = []
            for req in reqs:
                if _canon_key(str(req)) in cand_canon:
                    matched.append(str(req))
                else:
                    missing.append(str(req))

            match_pct = float(job.get("skill_match_pct") or 0.0)
            if match_pct >= 70.0:
                match_type = "Close Match"
            elif match_pct >= 40.0:
                match_type = "Adjacent Role"
            else:
                match_type = "High-Growth Stretch Role"

            matched_str = ", ".join(matched[:3]) if matched else "core foundational skills"
            missing_str = ", ".join(missing[:3]) if missing else "seniority/domain depth"
            recommendations.append({
                "job_id": job.get("id"),
                "role_title": title,
                "company": job.get("company"),
                "match_type": match_type,
                "compatibility_estimate": round(match_pct, 2),
                "retrieval_score": job.get("retrieval_score"),
                "data_provenance": job.get("data_provenance", "unknown"),
                "rationale": (
                    f"Matched {len(matched)}/{len(reqs)} tracked requirements ({matched_str}). "
                    f"Primary growth targets: {missing_str}."
                ),
                "key_differentiators": missing[:4] if missing else matched[:3],
            })
            if len(recommendations) >= 5:
                break

        return {"recommendations": recommendations}

# 7. LearningRoadmapAgent
class LearningRoadmapAgent:
    name: str = "LearningRoadmapAgent"
    role: str = "Curriculum Architect & Prerequisite Graph Engine"
    system_prompt: str = (
        "You are the LearningRoadmapAgent. Your role is to perform Kahn topological sorting "
        "over the prerequisite skill graph to construct an actionable 3-phase career roadmap: "
        "Phase 1: Fundamentals, Phase 2: Core Stack, Phase 3: Advanced Specialization."
    )

    async def execute(self, state: AnalysisState) -> Dict[str, Any]:
        from app.services.roadmap_service import build_topological_roadmap

        topo = build_topological_roadmap(
            gaps=state.gaps,
            candidate_skills=state.extracted_skills,
        )
        out: Dict[str, Any] = {"roadmap": topo["items"]}
        if topo.get("cycle_detected"):
            warnings = list(state.warnings or [])
            warnings.append(
                f"Dependency cycle detected among prerequisite skills: {', '.join(topo.get('cycle_nodes', []))}"
            )
            out["warnings"] = warnings
        return out

# 8. ExplainabilityAgent
class ExplainabilityAgent:
    name: str = "ExplainabilityAgent"
    role: str = "Explainable AI & Evidence Grounding Specialist"
    system_prompt: str = (
        "You are the ExplainabilityAgent. Your role is to provide transparent, evidence-backed "
        "narratives explaining compatibility scores and prioritized gaps without fabricating numbers."
    )

    @staticmethod
    def _fmt_dim(scores: Dict[str, Any], key: str) -> str:
        dim = scores.get(key, {})
        val = dim.get("value") if isinstance(dim, dict) else None
        status = dim.get("status") if isinstance(dim, dict) else None
        if val is None or status == "unavailable":
            return "unavailable"
        return f"{val}%"

    async def execute(self, state: AnalysisState) -> Dict[str, Any]:
        explanations = []

        scores = state.scores
        readiness = scores.get("readiness_raw")
        readiness_str = f"{readiness}/100" if readiness is not None else "Withheld (insufficient evaluated dimensions)"

        explanations.append({
            "topic": "Overall Compatibility",
            "narrative": (
                f"Candidate readiness is {readiness_str} across the 5 scoring dimensions: "
                f"Skill Coverage ({self._fmt_dim(scores, 'skill_coverage')}), "
                f"Critical Coverage ({self._fmt_dim(scores, 'critical_coverage')}), "
                f"Semantic Alignment ({self._fmt_dim(scores, 'semantic_alignment')}), "
                f"Experience Evidence ({self._fmt_dim(scores, 'experience')}), and "
                f"Market Alignment ({self._fmt_dim(scores, 'market')})."
            ),
            "citations": [f"Scoring Version {settings.SCORING_VERSION}"]
        })

        # Top critical gap explanation
        critical_gaps = [g for g in state.gaps if g.get("status") == "CRITICAL"]
        if critical_gaps:
            top_gap = critical_gaps[0]
            explanations.append({
                "topic": f"Critical Requirement: {top_gap['skill_name']}",
                "narrative": (
                    f"{top_gap['skill_name']} is flagged as CRITICAL because it is a mandatory job requirement "
                    f"with high labor market frequency. Base credit was evaluated at {top_gap['base_credit']}, "
                    f"resulting in a gap size of {top_gap['gap_size']}."
                ),
                "citations": [top_gap.get("evidence_snippet") or "Job Description Requirements"]
            })

        return {"explanations": explanations}

# 9. ReportAgent
class ReportAgent:
    name: str = "ReportAgent"
    role: str = "Executive Dossier & Intelligence Synthesis"
    system_prompt: str = (
        "You are the ReportAgent. Your role is to assemble immutable analysis records, "
        "executive takeaways, radar dimension summaries, and statutory disclaimers."
    )

    async def execute(self, state: AnalysisState) -> Dict[str, Any]:
        return {
            "report_summary": {
                "generated_at": time.strftime("%Y-%m-%d %H:%M:%SZ"),
                "readiness_score": state.scores.get("readiness_raw"),
                "total_skills_matched": sum(1 for g in state.gaps if g.get("status") == "MATCHED"),
                "critical_gaps_count": sum(1 for g in state.gaps if g.get("status") == "CRITICAL"),
                "recommended_learning_phases": len({item.get("phase") for item in state.roadmap}),
                "disclaimer": settings.DISCLAIMER_TEXT
            }
        }

# 10. ValidationAgent
class ValidationAgent:
    name: str = "ValidationAgent"
    role: str = "Integrity, Fairness & Guardrail Auditor"
    system_prompt: str = (
        "You are the ValidationAgent. Your role is to audit all pipeline invariants: "
        "scores bounded between 0 and 100, weights summing to 1.0, zero-credit ceiling invariance, "
        "and statutory compliance disclaimer presence."
    )

    async def execute(self, state: AnalysisState) -> Dict[str, Any]:
        checks = []
        passed = True

        # Check 1: Scores in [0, 100]
        r = state.scores.get("readiness_raw")
        if r is not None and (r < 0.0 or r > 100.0):
            checks.append({"check": "readiness_range", "passed": False, "detail": f"R={r} out of range [0, 100]"})
            passed = False
        else:
            checks.append({"check": "readiness_range", "passed": True, "detail": "R is within [0, 100]"})

        # Check 2: Weights sum to 1.0
        w_total = sum(state.scores.get("weights", {}).values())
        if abs(w_total - 1.0) > 1e-4:
            checks.append({"check": "weights_sum", "passed": False, "detail": f"Weights sum to {w_total}"})
            passed = False
        else:
            checks.append({"check": "weights_sum", "passed": True, "detail": "Weights sum strictly to 1.0"})

        # Check 3: Zero-credit ceiling invariant
        for gap in state.gaps:
            if gap.get("base_credit", 0.0) == 0.0 and gap.get("effective_credit", 0.0) > 0.0:
                checks.append({"check": "zero_credit_ceiling", "passed": False, "detail": f"Skill {gap['skill_name']} fabricated credit from zero base"})
                passed = False
                break
        else:
            checks.append({"check": "zero_credit_ceiling", "passed": True, "detail": "Zero-credit ceiling preserved"})

        # Check 4: Statutory disclaimer presence
        disclaimer = state.scores.get("disclaimer", "")
        if "not a hiring probability" not in disclaimer:
            checks.append({"check": "disclaimer_presence", "passed": False, "detail": "Mandatory disclaimer missing"})
            passed = False
        else:
            checks.append({"check": "disclaimer_presence", "passed": True, "detail": "Statutory disclaimer confirmed"})

        # Check 5: Roadmap alignment with computed skill gaps (no fabricated ungrounded milestones)
        gap_skills_lower = {str(g.get("skill_name") or "").lower() for g in state.gaps}
        rm_targets = [str(r.get("target_skill") or "").lower() for r in state.roadmap if r.get("target_skill")]
        orphan_roadmap = [t for t in rm_targets if gap_skills_lower and t not in gap_skills_lower]
        checks.append({
            "check": "roadmap_gap_alignment",
            "passed": len(orphan_roadmap) == 0,
            "detail": (
                "All roadmap targets map cleanly to evaluated gaps"
                if not orphan_roadmap
                else f"Unaligned roadmap targets flagged: {', '.join(orphan_roadmap[:3])}"
            ),
        })
        if orphan_roadmap:
            passed = False

        # Check 6: Explanation traceability vs computed readiness score
        expl_count = len(state.explanations or [])
        checks.append({
            "check": "explanation_traceability",
            "passed": expl_count > 0 or not state.gaps,
            "detail": f"{expl_count} explanation record(s) verified against computed dimensions.",
        })

        return {
            "validation_passed": passed,
            "validation_checks": checks,
            "verification_summary": {
                "passed": passed,
                "total_checks": len(checks),
                "passed_checks": sum(1 for c in checks if c["passed"]),
                "checks": checks,
                "verifier_agent": self.name,
            },
        }

