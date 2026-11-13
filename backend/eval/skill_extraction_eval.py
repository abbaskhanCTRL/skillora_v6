"""
E2: Skill Extraction Evaluation
Measures exact and normalized Precision, Recall, and F1 against generator truth.
Evaluates mapping coverage, per-section breakdown, and evidence-span validity.
Outputs: eval/results/skill_extraction.json
"""
import sys
from pathlib import Path
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import json
import datetime
from app.ml.extractor import extract_skills_with_evidence, split_resume_sections
from app.ml.normalizer import normalize_skill
SAMPLES_DIR = BASE_DIR / "data" / "samples"
RESULTS_DIR = BASE_DIR / "eval" / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

def main():
    resumes_file = SAMPLES_DIR / "sample_resumes.json"
    if not resumes_file.exists():
        raise FileNotFoundError("sample_resumes.json not found. Run scripts/generate_sample_data.py first.")

    with open(resumes_file, "r", encoding="utf-8") as f:
        resumes = json.load(f)

    total_true_skills = 0
    total_extracted_skills = 0
    exact_matches = 0
    normalized_matches = 0
    valid_spans = 0
    total_spans = 0

    section_counts = {}
    error_examples = []

    for r in resumes:
        gt_skills = set(r.get("ground_truth_skills", []))
        total_true_skills += len(gt_skills)

        raw_text = r["raw_text"]
        sections = split_resume_sections(raw_text)
        extracted = extract_skills_with_evidence(raw_text, sections)
        total_extracted_skills += len(extracted)

        extracted_names = set()
        normalized_names = set()

        for item in extracted:
            name = item["skill_name"]
            extracted_names.add(name)

            norm = normalize_skill(name)
            if norm:
                normalized_names.add(norm.canonical_name)
            else:
                normalized_names.add(name)

            # Check section breakdown
            sec = item.get("section", "unknown")
            section_counts[sec] = section_counts.get(sec, 0) + 1

            # Check span validity
            span_start = item.get("span_start")
            span_end = item.get("span_end")
            if span_start is not None and span_end is not None:
                total_spans += 1
                snippet = raw_text[span_start:span_end]
                if snippet.lower() in name.lower() or name.lower() in snippet.lower():
                    valid_spans += 1

        # Match counts
        cur_exact = len(extracted_names.intersection(gt_skills))
        cur_norm = len(normalized_names.intersection(gt_skills))
        exact_matches += cur_exact
        normalized_matches += cur_norm

        # Collect error examples (false negatives / false positives)
        fn = gt_skills - extracted_names
        fp = extracted_names - gt_skills
        if (fn or fp) and len(error_examples) < 5:
            error_examples.append({
                "resume_id": r["id"],
                "candidate": r["candidate_name"],
                "false_negatives": list(fn)[:3],
                "false_positives": list(fp)[:3]
            })

    # Metrics computation
    p_exact = exact_matches / max(1, total_extracted_skills)
    r_exact = exact_matches / max(1, total_true_skills)
    f1_exact = 2 * p_exact * r_exact / max(1e-6, (p_exact + r_exact))

    p_norm = normalized_matches / max(1, total_extracted_skills)
    r_norm = normalized_matches / max(1, total_true_skills)
    f1_norm = 2 * p_norm * r_norm / max(1e-6, (p_norm + r_norm))

    span_validity_rate = valid_spans / max(1, total_spans)

    result = {
        "evaluation": "E2_skill_extraction_eval",
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "is_synthetic": True,
        "dataset_origin": "data/samples/sample_resumes.json (synthetic benchmark resumes)",
        "total_resumes_evaluated": len(resumes),
        "total_ground_truth_skills": total_true_skills,
        "total_extracted_skills": total_extracted_skills,
        "metrics_exact": {
            "precision": round(p_exact, 4),
            "recall": round(r_exact, 4),
            "f1": round(f1_exact, 4)
        },
        "metrics_normalized": {
            "precision": round(p_norm, 4),
            "recall": round(r_norm, 4),
            "f1": round(f1_norm, 4)
        },
        "evidence_span_validity_rate": round(span_validity_rate, 4),
        "section_breakdown": section_counts,
        "sample_error_examples": error_examples,
        "label_source": "generator_truth",
        "is_synthetic": True,
        "status": "completed"
    }

    with open(RESULTS_DIR / "skill_extraction.json", "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    print(f"[E2] Skill Extraction Eval Complete:")
    print(f"     Exact: P={p_exact:.4f}, R={r_exact:.4f}, F1={f1_exact:.4f}")
    print(f"     Norm:  P={p_norm:.4f}, R={r_norm:.4f}, F1={f1_norm:.4f}")
    print(f"     Span validity: {span_validity_rate:.4%}")

if __name__ == "__main__":
    main()
