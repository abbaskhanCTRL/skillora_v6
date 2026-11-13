from unittest.mock import patch

from app.ml.scoring import scoring_engine


def test_scoring_golden_anchor_end_to_end():
    """
    Reproduces Golden Anchor 3.11 inside ScoringEngine:
    Python exact p=40, SQL missing, Docker semantic cos=0.80 p=unknown -> S_skill == 47.43
    """
    cand = [
        {"skill_name": "Python", "canonical_id": "python", "section": "skills"},
        {"skill_name": "Container Tool", "canonical_id": "container_tool", "section": "skills"},
    ]
    reqs = [
        {"skill_name": "Python", "importance": "required", "expected_level": 0.70},
        {"skill_name": "SQL", "importance": "required", "expected_level": 0.70},
        {"skill_name": "Docker", "importance": "required", "expected_level": 0.70},
    ]

    # Deterministic embeddings producing cos(Docker, Container Tool) == 0.80 exactly
    emb_map = {
        "Python": [1.0, 0.0, 0.0],
        "SQL": [0.0, 1.0, 0.0],
        "Docker": [0.0, 0.0, 1.0],
        "Container Tool": [0.6, 0.0, 0.8],
    }
    with patch("app.ml.scoring.get_text_embedding", side_effect=lambda txt: emb_map.get(txt, [0.0, 0.0, 0.0])):
        res = scoring_engine.compute_scores(
            candidate_skills=cand,
            job_requirements=reqs,
            proficiencies={"Python": 40.0},
            candidate_years=None,
            job_years_required=None,
            candidate_embeddings_dict={"Python": emb_map["Python"], "Container Tool": emb_map["Container Tool"]},
        )

    assert res["skill_coverage"]["value"] == 47.43
    assert res["experience"]["status"] == "unavailable"
    assert res["experience"]["value"] is None
    assert res["market"]["status"] == "unavailable"
    assert res["market"]["value"] is None
    assert res["partial"] is True
    assert abs(sum(res["effective_weights"].values()) - 1.0) < 1e-5
    assert res["effective_weights"]["experience"] == 0.0
    assert res["effective_weights"]["market"] == 0.0


def test_scoring_withholds_readiness_when_critical_or_skill_unavailable():
    # Optional-only job with provided low market frequencies -> Q empty -> S_critical unavailable -> readiness_raw withheld
    cand = [{"skill_name": "Python", "canonical_id": "python", "section": "experience"}]
    reqs = [{"skill_name": "Agile", "importance": "optional", "expected_level": 0.50}]
    res = scoring_engine.compute_scores(
        candidate_skills=cand,
        job_requirements=reqs,
        proficiencies={"Python": 80.0},
        candidate_years=3.0,
        job_years_required=2.0,
        market_data={"data_status": "available", "market_demand_map": {"python": 0.8}, "top_k_skills": ["python"]},
    )
    assert res["critical_coverage"]["status"] == "unavailable"
    assert res["readiness_raw"] is None
    assert res["partial"] is True
    assert sum(res["effective_weights"].values()) == 0.0


def test_canonical_related_match_works_through_aliases():
    credit, method, _ = scoring_engine.calculate_base_credit(
        {"Postgres"}, "SQL", cand_embeddings=None, req_embedding=None
    )
    assert credit == 0.40
    assert method == "RELATED_SKILL_ONLY"


def test_evidence_quality_uses_weighted_factors_not_hardcoded_088():
    cand = [{"skill_name": "Python", "canonical_id": "python", "section": "experience", "confidence": 0.90}]
    reqs = [{"skill_name": "Python", "importance": "required", "expected_level": 0.70}]
    res_no_mkt = scoring_engine.compute_scores(
        candidate_skills=cand,
        job_requirements=reqs,
        proficiencies={"Python": 80.0},
        candidate_years=3.0,
        job_years_required=2.0,
        market_data=None,
        extraction_quality=0.90,
    )
    res_with_mkt = scoring_engine.compute_scores(
        candidate_skills=cand,
        job_requirements=reqs,
        proficiencies={"Python": 80.0},
        candidate_years=3.0,
        job_years_required=2.0,
        market_data={
            "data_status": "available",
            "freshness_days": 1,
            "market_demand_map": {"python": 0.9},
            "top_k_skills": ["python"],
        },
        extraction_quality=0.90,
    )
    assert res_no_mkt["evidence_quality"]["score"] != 0.88
    assert res_with_mkt["evidence_quality"]["score"] > res_no_mkt["evidence_quality"]["score"]
    assert res_with_mkt["evidence_quality"]["factors"]["market_freshness"] == 1.0
    assert res_no_mkt["evidence_quality"]["factors"]["market_freshness"] == 0.0

