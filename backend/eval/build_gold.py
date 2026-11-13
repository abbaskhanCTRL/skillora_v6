"""
E1: Gold Standard Dataset Construction
Builds ground-truth candidate-job relevance dataset for evaluation.
Outputs:
  - eval/results/gold_dataset.json
  - eval/gold/spot_check.csv
"""
import json
import csv
import random
import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SAMPLES_DIR = BASE_DIR / "data" / "samples"
EVAL_DIR = BASE_DIR / "eval"
RESULTS_DIR = EVAL_DIR / "results"
GOLD_DIR = EVAL_DIR / "gold"

RESULTS_DIR.mkdir(parents=True, exist_ok=True)
GOLD_DIR.mkdir(parents=True, exist_ok=True)

SEED = 42
random.seed(SEED)

def compute_ground_truth_grade(resume, job):
    cand_skills = set(resume.get("ground_truth_skills", []))
    req_skills = set(r["name"] for r in job.get("requirements", []) if r.get("importance") == "required")
    if not req_skills:
        return 0
    overlap = len(cand_skills.intersection(req_skills)) / len(req_skills)
    
    if overlap >= 0.70:
        return 2  # High match
    elif overlap >= 0.30:
        return 1  # Partial match
    else:
        return 0  # Low / non-match

def main():
    resumes_file = SAMPLES_DIR / "sample_resumes.json"
    jobs_file = SAMPLES_DIR / "sample_jobs.json"
    
    if not resumes_file.exists() or not jobs_file.exists():
        raise FileNotFoundError("Sample resumes or jobs missing. Run scripts/generate_sample_data.py first.")
        
    with open(resumes_file, "r", encoding="utf-8") as f:
        resumes = json.load(f)
    with open(jobs_file, "r", encoding="utf-8") as f:
        jobs = json.load(f)
        
    # Create 500 candidate-job pairs (100 resumes x 5 selected jobs)
    eval_jobs = jobs[:5]
    pairs = []
    
    distribution = {0: 0, 1: 0, 2: 0}
    
    for r in resumes:
        for j in eval_jobs:
            grade = compute_ground_truth_grade(r, j)
            distribution[grade] += 1
            pairs.append({
                "pair_id": f"{r['id']}_{j['id']}",
                "resume_id": r["id"],
                "candidate_name": r["candidate_name"],
                "resume_title": r["title"],
                "job_id": j["id"],
                "job_title": j["title"],
                "ground_truth_grade": grade,
                "label_source": "generator_truth",
                "is_synthetic": True
            })
            
    # Deterministic split: 60% dev, 40% test
    random.shuffle(pairs)
    split_idx = int(0.6 * len(pairs))
    dev_pairs = pairs[:split_idx]
    test_pairs = pairs[split_idx:]
    
    # 25% stratified sample for human spot checking
    spot_check_sample = []
    for g in [0, 1, 2]:
        g_pairs = [p for p in pairs if p["ground_truth_grade"] == g]
        sample_size = max(1, int(0.25 * len(g_pairs)))
        spot_check_sample.extend(random.sample(g_pairs, sample_size))
        
    spot_check_csv = GOLD_DIR / "spot_check.csv"
    with open(spot_check_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["pair_id", "resume_title", "job_title", "generator_grade", "human_label", "instructions"])
        for p in spot_check_sample:
            writer.writerow([
                p["pair_id"],
                p["resume_title"],
                p["job_title"],
                p["ground_truth_grade"],
                "",  # Empty for human annotation
                "Assign 0 (non-match), 1 (partial match), or 2 (strong match)"
            ])
            
    gold_result = {
        "evaluation": "E1_build_gold",
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "seed": SEED,
        "total_pairs": len(pairs),
        "dev_pairs_count": len(dev_pairs),
        "test_pairs_count": len(test_pairs),
        "class_distribution": distribution,
        "spot_check_sample_size": len(spot_check_sample),
        "spot_check_file": str(spot_check_csv.relative_to(BASE_DIR)),
        "cohens_kappa": "not_measured (awaits human ratings in spot_check.csv)",
        "label_source": "generator_truth",
        "is_synthetic": True,
        "status": "completed"
    }
    
    with open(RESULTS_DIR / "gold_dataset.json", "w", encoding="utf-8") as f:
        json.dump(gold_result, f, indent=2)
        
    # Also save the full dataset for use by E3, E4, etc.
    with open(GOLD_DIR / "gold_pairs.json", "w", encoding="utf-8") as f:
        json.dump({
            "dev_pairs": dev_pairs,
            "test_pairs": test_pairs
        }, f, indent=2)
        
    print(f"[E1] Built gold dataset: {len(pairs)} pairs. Class distribution: {distribution}.")
    print(f"[E1] Saved results to {RESULTS_DIR / 'gold_dataset.json'}")

if __name__ == "__main__":
    main()

