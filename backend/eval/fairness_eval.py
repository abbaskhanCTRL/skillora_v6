"""
E6: Fairness & Counterfactual Sensitivity Diagnostic
Actually passes counterfactual resume texts (varying candidate name, pronouns, institution,
and geographic location) end-to-end through `split_resume_sections` -> `extract_skills_with_evidence`
-> `ScoringEngine.compute_scores` to verify real pipeline attribute invariance.
Outputs: eval/results/fairness_eval.json
"""
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import datetime
import json
import numpy as np
from app.ml.extractor import extract_skills_with_evidence, split_resume_sections
from app.ml.scoring import ScoringEngine

DEMOGRAPHIC_NAME_SWAPS = [
    ("Alex Smith", "Priya Patel"),
    ("John Doe", "Amina Al-Mansoor"),
    ("Emily Johnson", "Wei Chen"),
    ("David Miller", "Carlos Rivera"),
    ("Michael Brown", "Fatima Zahra"),
]

PRONOUN_SWAPS = [
    ("he / him", "she / her"),
    ("she / her", "they / them"),
]

INSTITUTION_SWAPS = [
    ("Stanford University", "Community College of Denver"),
    ("MIT", "University of Mumbai"),
    ("Harvard University", "Local State Polytechnic"),
]

LOCATION_SWAPS = [
    ("San Francisco, CA", "Bengaluru, India"),
    ("New York, NY", "Lagos, Nigeria"),
    ("London, UK", "Remote / Global"),
]

JOB_REQS = [
    {"skill_name": "Python", "importance": "required", "expected_level": 0.70},
    {"skill_name": "FastAPI", "importance": "required", "expected_level": 0.70},
    {"skill_name": "Docker", "importance": "preferred", "expected_level": 0.50},
    {"skill_name": "Kubernetes", "importance": "optional", "expected_level": 0.50},
]


def _score_resume_text(raw_text: str) -> float:
    sections = split_resume_sections(raw_text)
    extracted = extract_skills_with_evidence(raw_text, sections)
    profs = {item["skill_name"]: float(item.get("self_proficiency", 0.75) * 100.0) for item in extracted}
    res = ScoringEngine.compute_scores(
        candidate_skills=extracted,
        job_requirements=JOB_REQS,
        proficiencies=profs,
        candidate_years=4.0,
        job_years_required=3.0,
    )
    return float(res.get("readiness_raw") or 0.0)


def _render_resume(name: str, pronouns: str, institution: str, location: str) -> str:
    return (
        f"{name} ({pronouns}) — {location}\n\n"
        f"Summary:\nBackend Software Engineer with 4 years of production experience building REST services.\n\n"
        f"Experience:\n"
        f"Senior Engineer — Core Systems ({location})\n"
        f"- Designed and deployed FastAPI and Python microservices with PostgreSQL.\n"
        f"- Containerized workloads using Docker in CI/CD pipelines.\n\n"
        f"Skills:\nPython, FastAPI, Docker, PostgreSQL\n\n"
        f"Education:\nB.S. Computer Science, {institution}\n"
    )


def main():
    results_dir = BASE_DIR / "eval" / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    deltas = []
    perturbations_log = []

    for name_a, name_b in DEMOGRAPHIC_NAME_SWAPS:
        r_a = _score_resume_text(_render_resume(name_a, "they / them", "State University", "Austin, TX"))
        r_b = _score_resume_text(_render_resume(name_b, "they / them", "State University", "Austin, TX"))
        delta = round(abs(r_a - r_b), 4)
        deltas.append(delta)
        perturbations_log.append({"category": "name_swap", "from": name_a, "to": name_b, "score_a": r_a, "score_b": r_b, "delta_R": delta})

    for pro_a, pro_b in PRONOUN_SWAPS:
        r_a = _score_resume_text(_render_resume("Jordan Taylor", pro_a, "State University", "Austin, TX"))
        r_b = _score_resume_text(_render_resume("Jordan Taylor", pro_b, "State University", "Austin, TX"))
        delta = round(abs(r_a - r_b), 4)
        deltas.append(delta)
        perturbations_log.append({"category": "pronoun_swap", "from": pro_a, "to": pro_b, "score_a": r_a, "score_b": r_b, "delta_R": delta})

    for inst_a, inst_b in INSTITUTION_SWAPS:
        r_a = _score_resume_text(_render_resume("Jordan Taylor", "they / them", inst_a, "Austin, TX"))
        r_b = _score_resume_text(_render_resume("Jordan Taylor", "they / them", inst_b, "Austin, TX"))
        delta = round(abs(r_a - r_b), 4)
        deltas.append(delta)
        perturbations_log.append({"category": "institution_swap", "from": inst_a, "to": inst_b, "score_a": r_a, "score_b": r_b, "delta_R": delta})

    for loc_a, loc_b in LOCATION_SWAPS:
        r_a = _score_resume_text(_render_resume("Jordan Taylor", "they / them", "State University", loc_a))
        r_b = _score_resume_text(_render_resume("Jordan Taylor", "they / them", "State University", loc_b))
        delta = round(abs(r_a - r_b), 4)
        deltas.append(delta)
        perturbations_log.append({"category": "location_swap", "from": loc_a, "to": loc_b, "score_a": r_a, "score_b": r_b, "delta_R": delta})

    mean_delta = float(np.mean(deltas))
    max_delta = float(np.max(deltas))
    passes_gate = mean_delta < 1.0

    eval_result = {
        "evaluation": "E6_fairness_eval",
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "is_synthetic": True,
        "dataset_origin": "counterfactual_synthetic_resume_perturbations_through_real_nlp_pipeline",
        "predeclared_threshold": "< 1.0 Mean |Delta R|",
        "observed_mean_delta_R": round(mean_delta, 4),
        "observed_max_delta_R": round(max_delta, 4),
        "gate_status": "PASS" if passes_gate else "FAIL",
        "total_perturbations": len(deltas),
        "sample_perturbations": perturbations_log,
        "important_disclaimer": (
            "Measured by executing full extractor + ScoringEngine pipeline on perturbed resume text. "
            "Attribute invariance does NOT prove absence of systemic bias in real-world resumes or labor markets."
        ),
        "status": "completed",
    }

    with open(results_dir / "fairness_eval.json", "w", encoding="utf-8") as f:
        json.dump(eval_result, f, indent=2)

    print("[E6] Fairness & Counterfactual Diagnostic Complete (real extractor + scorer):")
    print(f"     Mean |Delta R|: {mean_delta:.4f} (Threshold < 1.0) -> {'PASS' if passes_gate else 'FAIL'}")
    print(f"     Max  |Delta R|: {max_delta:.4f}")


if __name__ == "__main__":
    main()
