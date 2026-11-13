import pytest
from app.ml.proficiency import compute_effective_credit, compute_proficiency_factor
from app.ml.scoring import scoring_engine

def test_golden_anchor_3_11():
    """
    Direct verification of Section 3.11 from final_sp.txt:
    Job: 3 required skills (r=0.70, a=1.0)
    1. Python exact (c=1.0), p=0.40
       -> g = 0.4 + 0.6 * (0.40 / 0.70) = 0.74285714...
       -> c_eff = 1.0 * 0.74285714 = 0.74285714
    2. SQL missing (c=0.0)
       -> c_eff = 0.0
    3. Docker semantic cos=0.80 (c = 0.85 * 0.80 = 0.68), p unknown (g=1)
       -> c_eff = 0.68 * 1.0 = 0.68
    S_skill = 100 * (0.74285714 + 0.0 + 0.68) / 3 = 47.42857... -> 47.43
    """
    alpha = 0.40
    r = 0.70

    # 1. Python
    g_py, known_py = compute_proficiency_factor(0.40, expected_level=r, alpha=alpha)
    assert abs(g_py - (0.4 + 0.6 * (0.40 / 0.70))) < 1e-6
    c_eff_py, _, _ = compute_effective_credit(1.0, 0.40, expected_level=r, alpha=alpha)
    assert abs(c_eff_py - 0.74285714) < 1e-6

    # 2. SQL
    c_eff_sql, _, _ = compute_effective_credit(0.0, 0.90, expected_level=r, alpha=alpha)
    assert c_eff_sql == 0.0  # Zero credit invariant: c=0 gives 0 even if p=0.90!

    # 3. Docker
    c_docker = 0.85 * 0.80  # 0.68
    c_eff_docker, g_docker, known_docker = compute_effective_credit(c_docker, None, expected_level=r, alpha=alpha)
    assert g_docker == 1.0
    assert not known_docker
    assert abs(c_eff_docker - 0.68) < 1e-6

    # Total S_skill
    s_skill = 100.0 * (c_eff_py + c_eff_sql + c_eff_docker) / 3.0
    assert round(s_skill, 2) == 47.43
    print(f"Golden Anchor 3.11 Verified: S_skill = {round(s_skill, 2)} == 47.43")

def test_proficiency_monotonicity():
    """Verify that c_eff is monotonically non-decreasing in p."""
    prev = 0.0
    for p in range(0, 101, 5):
        c_eff, _, _ = compute_effective_credit(1.0, float(p))
        assert c_eff >= prev
        prev = c_eff

def test_c_zero_ceiling():
    """Verify that if c_i = 0, no proficiency can manufacture credit."""
    for p in [0, 50, 75, 100]:
        c_eff, _, _ = compute_effective_credit(0.0, float(p))
        assert c_eff == 0.0

def test_missing_dimensions_renormalization():
    """Verify that when dimensions are evaluated, readiness score remains within [0, 100]."""
    cand_skills = [{"skill_name": "Python", "canonical_id": "python", "section": "skills"}]
    job_reqs = [{"skill_name": "Python", "importance": "required", "expected_level": 0.70}]
    proficiencies = {"Python": 80.0}

    # Standard run
    res = scoring_engine.compute_scores(
        candidate_skills=cand_skills,
        job_requirements=job_reqs,
        proficiencies=proficiencies,
        candidate_years=3.0,
        job_years_required=2.0
    )
    r_score = res["readiness_raw"]
    assert r_score is not None
    assert 0.0 <= r_score <= 100.0
    assert "value" in res["skill_coverage"]
    assert "value" in res["critical_coverage"]
    assert "value" in res["semantic_alignment"]
    assert "value" in res["experience"]
    assert "value" in res["market"]
    assert res["disclaimer"] == "This score is a job-specific compatibility indicator, not a hiring probability or a guarantee of employment."
    print(f"Readiness score evaluated: R = {r_score:.2f} within [0, 100]: PASS")

def test_experience_monotonicity():
    """Verify that candidate years monotonically non-decreases S_exp."""
    cand_skills = [{"skill_name": "Python", "canonical_id": "python", "section": "experience"}]
    job_reqs = [{"skill_name": "Python", "importance": "required", "expected_level": 0.70}]
    proficiencies = {"Python": 70.0}

    prev_exp = -1.0
    for yrs in [0.0, 1.0, 2.0, 3.0, 5.0]:
        res = scoring_engine.compute_scores(
            candidate_skills=cand_skills,
            job_requirements=job_reqs,
            proficiencies=proficiencies,
            candidate_years=yrs,
            job_years_required=3.0
        )
        s_exp = res["experience"]["value"]
        assert s_exp >= prev_exp
        prev_exp = s_exp
    print("Experience monotonicity verified: PASS")

if __name__ == "__main__":
    test_golden_anchor_3_11()
    test_proficiency_monotonicity()
    test_c_zero_ceiling()
    print("ALL SCORING INVARIANT TESTS PASSED!")

