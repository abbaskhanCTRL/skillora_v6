"""
E10: Calibration Evaluation
Measures probability calibration of actual ScoringEngine compatibility scores against
held-out gold relevance pairs (`eval/gold/gold_pairs.json` built from sample resumes/jobs).
NOTE: Underlying corpus (`sample_resumes.json` / `sample_jobs.json`) is synthetic benchmark data.
Outputs: eval/results/calibration_eval.json
"""
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import datetime
import json
import numpy as np
from sklearn.linear_model import LogisticRegression
from app.ml.scoring import ScoringEngine


def compute_ece(y_true, y_prob, n_bins=5):
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    bin_details = []
    for i in range(n_bins):
        idx = (y_prob >= bins[i]) & (y_prob < bins[i + 1])
        if i == n_bins - 1:
            idx = (y_prob >= bins[i]) & (y_prob <= bins[i + 1])
        bin_count = int(np.sum(idx))
        if bin_count > 0:
            bin_acc = float(np.mean(y_true[idx]))
            bin_conf = float(np.mean(y_prob[idx]))
            ece += (bin_count / len(y_prob)) * abs(bin_acc - bin_conf)
            bin_details.append(
                {
                    "bin": f"[{bins[i]:.1f}, {bins[i+1]:.1f}]",
                    "count": bin_count,
                    "confidence": round(bin_conf, 4),
                    "accuracy": round(bin_acc, 4),
                }
            )
    return round(float(ece), 4), bin_details


def compute_brier(y_true, y_prob):
    return round(float(np.mean((y_prob - y_true) ** 2)), 4)


def main():
    results_dir = BASE_DIR / "eval" / "results"
    gold_dir = BASE_DIR / "eval" / "gold"
    samples_dir = BASE_DIR / "data" / "samples"
    results_dir.mkdir(parents=True, exist_ok=True)

    gold_file = gold_dir / "gold_pairs.json"
    if not gold_file.exists():
        raise FileNotFoundError("gold_pairs.json not found. Run eval/build_gold.py first.")

    with open(gold_file, "r", encoding="utf-8") as f:
        gold_data = json.load(f)
    with open(samples_dir / "sample_resumes.json", "r", encoding="utf-8") as f:
        resumes_map = {r["id"]: r for r in json.load(f)}
    with open(samples_dir / "sample_jobs.json", "r", encoding="utf-8") as f:
        jobs_map = {j["id"]: j for j in json.load(f)}

    dev_pairs = gold_data.get("dev_pairs", [])
    test_pairs = gold_data.get("test_pairs", [])

    def score_pairs_with_engine(pairs):
        y_true = []
        raw_scores = []
        for p in pairs:
            r = resumes_map.get(p["resume_id"])
            j = jobs_map.get(p["job_id"])
            if not r or not j:
                continue
            y_true.append(1 if p["ground_truth_grade"] == 2 else 0)
            cand_skills = [
                {"skill_name": s, "confidence": 0.90, "section": "experience"}
                for s in r["ground_truth_skills"]
            ]
            job_reqs = [
                {
                    "skill_name": req["name"],
                    "importance": req["importance"],
                    "expected_level": req["expected_level"],
                }
                for req in j["requirements"]
            ]
            profs = {s: 75.0 for s in r["ground_truth_skills"]}
            res = ScoringEngine.compute_scores(
                candidate_skills=cand_skills,
                job_requirements=job_reqs,
                proficiencies=profs,
                candidate_years=float(r["years_experience"]),
                job_years_required=float(j["years_required"]),
            )
            raw_scores.append(max(0.0, min(1.0, float(res.get("readiness_raw") or 0.0) / 100.0)))
        return np.array(y_true, dtype=float), np.array(raw_scores, dtype=float)

    y_dev, s_dev = score_pairs_with_engine(dev_pairs)
    y_test, s_test = score_pairs_with_engine(test_pairs)

    ece_before, bins_before = compute_ece(y_test, s_test, n_bins=5)
    brier_before = compute_brier(y_test, s_test)

    lr = LogisticRegression()
    lr.fit(s_dev.reshape(-1, 1), y_dev)
    s_test_calibrated = lr.predict_proba(s_test.reshape(-1, 1))[:, 1]

    ece_after, bins_after = compute_ece(y_test, s_test_calibrated, n_bins=5)
    brier_after = compute_brier(y_test, s_test_calibrated)
    reduction_pct = (
        round(((ece_before - ece_after) / ece_before) * 100.0, 1) if ece_before > 0 else 0.0
    )

    result = {
        "evaluation": "E10_calibration_eval",
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "is_synthetic": True,
        "dataset_origin": "gold_pairs_over_synthetic_sample_resumes_and_jobs",
        "target": "gold_relevance",
        "dev_sample_size": int(len(y_dev)),
        "test_sample_size": int(len(y_test)),
        "calibration_method": "Platt Scaling (Logistic Regression fitted on real ScoringEngine dev outputs)",
        "metrics": {
            "ece_before": ece_before,
            "ece_after": ece_after,
            "ece_reduction_pct": reduction_pct,
            "brier_before": brier_before,
            "brier_after": brier_after,
        },
        "reliability_bins_before": bins_before,
        "reliability_bins_after": bins_after,
        "important_disclaimer": (
            "Measured on actual deterministic ScoringEngine outputs over synthetic gold pairs. "
            "Calibrated probabilities estimate job-requirement relevance ONLY, never hiring probability."
        ),
        "status": "completed",
    }

    with open(results_dir / "calibration_eval.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    print("[E10] Calibration Evaluation Complete (real ScoringEngine over synthetic gold pairs):")
    print(f"      ECE Before:   {ece_before:.4f} -> ECE After:   {ece_after:.4f} (Reduction: {reduction_pct}%)")
    print(f"      Brier Before: {brier_before:.4f} -> Brier After: {brier_after:.4f}")


if __name__ == "__main__":
    main()
