"""
SKILLORA V6 — Mathematical Integrity & Invariant Test Suite
Validates locked 5-D scoring mathematics, zero-evidence ceiling, proficiency scope,
duplicate resistance, missing dimension renormalization, and edge-case handling.
"""
import copy
from datetime import datetime
import pytest

from app.ml.extractor import estimate_candidate_years
from app.ml.proficiency import compute_effective_credit, compute_proficiency_factor
from app.ml.scoring import scoring_engine
from app.ml.forecasting import holt_forecast_with_status


# --- Invariant 1: Score Boundaries [0.0, 100.0] ---
def test_invariant_1_score_boundaries():
    cand_skills = [
        {"skill_name": "Python", "canonical_id": "python", "section": "skills"},
        {"skill_name": "SQL", "canonical_id": "sql", "section": "skills"},
    ]
    job_reqs = [
        {"skill_name": "Python", "canonical_id": "python", "importance": "required", "expected_level": 0.70},
        {"skill_name": "Docker", "canonical_id": "docker", "importance": "required", "expected_level": 0.70},
    ]
    res = scoring_engine.compute_scores(
        candidate_skills=cand_skills,
        job_requirements=job_reqs,
        proficiencies={"Python": 75.0},
        candidate_years=2.0,
        job_years_required=3.0,
    )
    for dim_key in ["skill_coverage", "critical_coverage", "semantic_alignment", "experience"]:
        val = res[dim_key]["value"]
        if val is not None:
            assert 0.0 <= val <= 100.0, f"{dim_key} value {val} out of bounds [0, 100]"
    if res["readiness_raw"] is not None:
        assert 0.0 <= res["readiness_raw"] <= 100.0


# --- Invariant 2: Evidence Ceiling (c_i = 0 => c_eff = 0) ---
def test_invariant_2_zero_evidence_ceiling():
    for rating in [0.0, 10.0, 50.0, 80.0, 100.0, 120.0]:
        c_eff, g, known = compute_effective_credit(
            base_credit=0.0,
            proficiency=rating,
            expected_level=0.70,
            alpha=0.40,
        )
        assert c_eff == 0.0, f"Zero evidence manufactured credit {c_eff} for self-rating {rating}"


# --- Invariant 3: Proficiency Scope (S_critical, S_exp, S_market strictly invariant) ---
def test_invariant_3_proficiency_scope_isolation():
    cand = [
        {"skill_name": "Python", "canonical_id": "python", "section": "experience", "confidence": 0.90},
        {"skill_name": "PostgreSQL", "canonical_id": "postgresql", "section": "experience", "confidence": 0.90},
    ]
    reqs = [
        {"skill_name": "Python", "canonical_id": "python", "importance": "required", "expected_level": 0.70},
        {"skill_name": "PostgreSQL", "canonical_id": "postgresql", "importance": "required", "expected_level": 0.70},
        {"skill_name": "Docker", "canonical_id": "docker", "importance": "required", "expected_level": 0.70},
    ]
    mkt = {
        "data_status": "available",
        "market_demand_map": {"python": 0.9, "postgresql": 0.8, "docker": 0.7},
        "top_k_skills": ["python", "postgresql", "docker"],
    }

    res_p10 = scoring_engine.compute_scores(
        candidate_skills=cand,
        job_requirements=reqs,
        proficiencies={"Python": 10.0, "PostgreSQL": 10.0},
        candidate_years=4.0,
        job_years_required=3.0,
        market_data=mkt,
        extraction_quality=0.90,
    )
    res_p90 = scoring_engine.compute_scores(
        candidate_skills=cand,
        job_requirements=reqs,
        proficiencies={"Python": 90.0, "PostgreSQL": 90.0},
        candidate_years=4.0,
        job_years_required=3.0,
        market_data=mkt,
        extraction_quality=0.90,
    )

    # S_critical, S_exp, and S_market must be IDENTICAL
    assert res_p10["critical_coverage"]["value"] == res_p90["critical_coverage"]["value"]
    assert res_p10["experience"]["value"] == res_p90["experience"]["value"]
    assert res_p10["market"]["value"] == res_p90["market"]["value"]

    # S_skill must monotonically respond to proficiency
    assert res_p90["skill_coverage"]["value"] > res_p10["skill_coverage"]["value"]


# --- Invariant 4: Critical Dimension Independence ---
def test_invariant_4_critical_dimension_evidence_only():
    cand = [{"skill_name": "Python", "canonical_id": "python", "section": "skills"}]
    reqs = [
        {"skill_name": "Python", "canonical_id": "python", "importance": "required", "expected_level": 0.70},
        {"skill_name": "Kubernetes", "canonical_id": "kubernetes", "importance": "required", "expected_level": 0.70},
    ]
    # In absence of external market data, all required skills form Q
    res_zero_prof = scoring_engine.compute_scores(
        candidate_skills=cand,
        job_requirements=reqs,
        proficiencies={"Python": 0.0},
    )
    res_full_prof = scoring_engine.compute_scores(
        candidate_skills=cand,
        job_requirements=reqs,
        proficiencies={"Python": 100.0},
    )
    # Python has c_i=1.0, Kubernetes has c_i=0.0 -> S_critical = 100 * (1.0 + 0.0) / 2 = 50.0
    assert res_zero_prof["critical_coverage"]["value"] == 50.0
    assert res_full_prof["critical_coverage"]["value"] == 50.0


# --- Invariant 5: Locked Base Weights ---
def test_invariant_5_locked_base_weights():
    res = scoring_engine.compute_scores(
        candidate_skills=[{"skill_name": "Python", "canonical_id": "python"}],
        job_requirements=[{"skill_name": "Python", "canonical_id": "python", "importance": "required"}],
        proficiencies={"Python": 80.0},
    )
    w = res["weights"]
    assert w["skill_coverage"] == 0.35
    assert w["critical_coverage"] == 0.30
    assert w["semantic_alignment"] == 0.15
    assert w["experience"] == 0.10
    assert w["market"] == 0.10
    assert abs(sum(w.values()) - 1.0) < 1e-6


# --- Invariant 6: Partial Scoring & Weight Renormalization ---
def test_invariant_6_missing_dimension_renormalization():
    cand = [{"skill_name": "Python", "canonical_id": "python", "section": "experience"}]
    reqs = [{"skill_name": "Python", "canonical_id": "python", "importance": "required", "expected_level": 0.70}]

    # Case A: Experience & Market unavailable
    res_partial = scoring_engine.compute_scores(
        candidate_skills=cand,
        job_requirements=reqs,
        proficiencies={"Python": 80.0},
        candidate_years=None,
        job_years_required=None,
        market_data=None,
    )
    assert res_partial["partial"] is True
    eff = res_partial["effective_weights"]
    assert eff["experience"] == 0.0
    assert eff["market"] == 0.0
    # Remaining active weights: 0.35 + 0.30 + 0.15 = 0.80
    assert abs(eff["skill_coverage"] - (0.35 / 0.80)) < 1e-4
    assert abs(eff["critical_coverage"] - (0.30 / 0.80)) < 1e-4
    assert abs(eff["semantic_alignment"] - (0.15 / 0.80)) < 1e-4
    assert abs(sum(eff.values()) - 1.0) < 1e-4


# --- Invariant 7: No False Zero for Missing Data ---
def test_invariant_7_no_false_zero_for_unavailable_data():
    cand = [{"skill_name": "Python", "canonical_id": "python"}]
    reqs = [{"skill_name": "Python", "canonical_id": "python", "importance": "required"}]
    res = scoring_engine.compute_scores(
        candidate_skills=cand,
        job_requirements=reqs,
        proficiencies={"Python": 80.0},
        candidate_years=None,
        market_data=None,
    )
    assert res["experience"]["status"] == "unavailable"
    assert res["experience"]["value"] is None
    assert res["market"]["status"] == "unavailable"
    assert res["market"]["value"] is None


# --- Invariant 8: Duplicate Resistance ---
def test_invariant_8_duplicate_resistance():
    cand = [{"skill_name": "Python", "canonical_id": "python", "section": "skills"}]
    # Job requirements with repeated canonical skill "python"
    reqs_single = [
        {"skill_name": "Python", "canonical_id": "python", "importance": "required", "expected_level": 0.70},
        {"skill_name": "Docker", "canonical_id": "docker", "importance": "required", "expected_level": 0.70},
    ]
    reqs_with_dups = [
        {"skill_name": "Python", "canonical_id": "python", "importance": "required", "expected_level": 0.70},
        {"skill_name": "Python Programming", "canonical_id": "python", "importance": "required", "expected_level": 0.70},
        {"skill_name": "Docker", "canonical_id": "docker", "importance": "required", "expected_level": 0.70},
    ]

    res_single = scoring_engine.compute_scores(
        candidate_skills=cand,
        job_requirements=reqs_single,
        proficiencies={"Python": 80.0},
    )
    res_dups = scoring_engine.compute_scores(
        candidate_skills=cand,
        job_requirements=reqs_with_dups,
        proficiencies={"Python": 80.0},
    )

    # Duplicate canonical requirements must be deduplicated: S_skill should be identical
    assert res_dups["skill_coverage"]["value"] == res_single["skill_coverage"]["value"]
    # And gaps list should not have duplicate entries for python
    gap_cids = [g["canonical_id"] for g in res_dups["gaps"]]
    assert len(gap_cids) == len(set(gap_cids))


# --- Invariant 9: Determinism ---
def test_invariant_9_determinism():
    cand = [
        {"skill_name": "Python", "canonical_id": "python", "section": "skills"},
        {"skill_name": "FastAPI", "canonical_id": "fastapi", "section": "skills"},
    ]
    reqs = [
        {"skill_name": "Python", "canonical_id": "python", "importance": "required", "expected_level": 0.70},
        {"skill_name": "FastAPI", "canonical_id": "fastapi", "importance": "preferred", "expected_level": 0.60},
        {"skill_name": "Docker", "canonical_id": "docker", "importance": "required", "expected_level": 0.70},
    ]
    mkt = {
        "data_status": "available",
        "market_demand_map": {"python": 0.85, "fastapi": 0.70, "docker": 0.65},
        "top_k_skills": ["python", "fastapi", "docker"],
    }
    runs = [
        scoring_engine.compute_scores(
            candidate_skills=copy.deepcopy(cand),
            job_requirements=copy.deepcopy(reqs),
            proficiencies={"Python": 75.0, "FastAPI": 80.0},
            candidate_years=3.0,
            job_years_required=2.0,
            market_data=mkt,
            extraction_quality=0.88,
        )
        for _ in range(3)
    ]
    assert runs[0]["readiness_raw"] == runs[1]["readiness_raw"] == runs[2]["readiness_raw"]
    assert runs[0]["skill_coverage"]["value"] == runs[1]["skill_coverage"]["value"] == runs[2]["skill_coverage"]["value"]
    assert runs[0]["critical_coverage"]["value"] == runs[1]["critical_coverage"]["value"]


# --- Invariant 10: Experience Overlapping Date Merging ---
def test_invariant_10_experience_date_merging():
    # Job 1: 2018-2021 (3 yrs), Job 2: 2020-2023 (overlap 2020-2021) -> Merged span 2018-2023 = 5 yrs (NOT 6)
    text_overlap = "EXPERIENCE\nSenior Developer (2018 - 2021)\nLead Architect (2020 - 2023)"
    yrs = estimate_candidate_years(text_overlap)
    assert yrs == 5.0

    # Job with Present: 2022 to Present
    text_present = "EXPERIENCE\nSoftware Engineer (2022 - Present)"
    current_yr = datetime.now().year
    yrs_pres = estimate_candidate_years(text_present)
    assert yrs_pres == float(current_yr - 2022)

    # Explicit duration
    text_explicit = "EXPERIENCE\n7 years of experience in backend services"
    assert estimate_candidate_years(text_explicit) == 7.0


# --- Invariant 11: Forecasting Insufficient Data Safety ---
def test_invariant_11_forecasting_no_fabrication():
    # Less than 4 quarterly observations must return 'unavailable', never fabricate 50.0
    short_series = [10.0, 12.0]
    fc = holt_forecast_with_status(short_series)
    assert fc["status"] == "unavailable"
    assert fc["forecasts"] == []


# --- Invariant 12: Monotonicity of Evidence ---
def test_invariant_12_evidence_credit_monotonicity():
    reqs = [
        {"skill_name": "Python", "canonical_id": "python", "importance": "required", "expected_level": 0.70},
        {"skill_name": "Docker", "canonical_id": "docker", "importance": "required", "expected_level": 0.70},
    ]
    # Low evidence vs high evidence
    cand_low = [{"skill_name": "Python", "canonical_id": "python", "section": "skills", "confidence": 0.30}]
    cand_high = [{"skill_name": "Python", "canonical_id": "python", "section": "experience", "confidence": 0.95}]

    res_low = scoring_engine.compute_scores(
        candidate_skills=cand_low,
        job_requirements=reqs,
        proficiencies={"Python": 70.0},
    )
    res_high = scoring_engine.compute_scores(
        candidate_skills=cand_high,
        job_requirements=reqs,
        proficiencies={"Python": 70.0},
    )
    assert res_high["skill_coverage"]["value"] >= res_low["skill_coverage"]["value"]


# --- Invariant 13: Reciprocal Rank Fusion Boundedness & Monotonicity ---
def test_invariant_13_rrf_mathematical_properties():
    from app.ml.retrieval import hybrid_rrf
    dense = ["docA", "docB", "docC"]
    lexical = ["docB", "docA", "docC"]
    k = 60
    fused = hybrid_rrf(dense, lexical, k=k)
    fused_dict = dict(fused)

    # Theoretical maximum score for a doc ranked #1 in both is 2 / (60 + 1) = 2/61 ≈ 0.03278688
    max_theoretical = 2.0 / (k + 1)
    for doc_id, score in fused:
        assert 0.0 < score <= max_theoretical

    # docA has ranks (1, 2) -> 1/61 + 1/62
    # docB has ranks (2, 1) -> 1/62 + 1/61 (identical to docA)
    # docC has ranks (3, 3) -> 1/63 + 1/63 (strictly lower)
    assert abs(fused_dict["docA"] - fused_dict["docB"]) < 1e-9
    assert fused_dict["docA"] > fused_dict["docC"]


# --- Invariant 14: What-If Skill Acquisition Monotonicity ---
def test_invariant_14_what_if_acquisition_monotonicity():
    cand_skills = [{"skill_name": "Python", "canonical_id": "python", "section": "skills"}]
    job_reqs = [
        {"skill_name": "Python", "canonical_id": "python", "importance": "required", "expected_level": 0.70},
        {"skill_name": "Docker", "canonical_id": "docker", "importance": "required", "expected_level": 0.70},
        {"skill_name": "PostgreSQL", "canonical_id": "postgresql", "importance": "required", "expected_level": 0.70},
    ]
    base_res = scoring_engine.compute_scores(
        candidate_skills=cand_skills,
        job_requirements=job_reqs,
        proficiencies={"Python": 80.0},
    )
    # Simulate candidate acquiring Docker with evidence
    simulated_cand_skills = cand_skills + [
        {"skill_name": "Docker", "canonical_id": "docker", "section": "experience", "confidence": 0.90}
    ]
    simulated_res = scoring_engine.compute_scores(
        candidate_skills=simulated_cand_skills,
        job_requirements=job_reqs,
        proficiencies={"Python": 80.0, "Docker": 80.0},
    )
    assert simulated_res["readiness_raw"] >= base_res["readiness_raw"]
    assert simulated_res["skill_coverage"]["value"] > base_res["skill_coverage"]["value"]


# --- Invariant 15: Institutional Analytics Privacy & Differencing Defense Constants ---
def test_invariant_15_institutional_privacy_thresholds():
    from app.services.institutional_analytics_service import InstitutionalAnalyticsService
    assert InstitutionalAnalyticsService.MIN_COHORT_ANALYTICS_SIZE >= 10
    assert InstitutionalAnalyticsService.MIN_OUTCOMES_COHORT_SIZE >= 30
    assert InstitutionalAnalyticsService.SUPPRESSION_THRESHOLD == 5

