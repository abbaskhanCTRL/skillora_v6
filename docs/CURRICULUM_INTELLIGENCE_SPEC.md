# SKILLORA V6 — Curriculum Intelligence & Market Gap Analyzer Specification (Phase 7)

## 1. Objective & Scope

The Curriculum Intelligence Engine provides academic departments and curriculum committees with an automated, explainable mechanism to:
1. Ingest official course descriptions and syllabus texts.
2. Extract canonical skills mapped to the SKILLORA 529-node skill taxonomy.
3. Support human-in-the-loop validation (approval/rejection) by faculty and program chairs.
4. Calculate explainable program taxonomy coverage.
5. Benchmark approved curricula against real, active database job descriptions (Curriculum-to-Market Gap Analyzer).

---

## 2. Human-in-the-Loop Syllabus AI Skill Extraction

### Extraction Pipeline
1. **Syllabus Pre-processing**: Cleans and segments official course syllabus text into learning outcomes, weekly lecture topics, lab assignments, and project requirements.
2. **Canonical Matching**: Uses SKILLORA's `Normalizer` and canonical taxonomy aliases to identify exact and semantic skill mentions.
3. **Evidence Snippet Extraction**: For every candidate skill, locates the exact sentence or paragraph in the syllabus containing the skill or related activity.
4. **Confidence Scoring**: Assigns an extraction confidence score $\in [0.5, 0.98]$ based on text density and phrase match precision.
5. **Human Review Queue**: Inserts candidate mappings into `course_skill_mappings` with status `pending_review`. Extracted skills **do not** impact coverage metrics or gap analysis until reviewed and approved by faculty.

### Approval / Rejection Workflow
Faculty members and institutional admins review each mapping via:
`POST /api/v1/institutions/{org_id}/courses/{course_id}/mappings/{mapping_id}/review`
- `review_status`: `approved` or `rejected`.
- `reviewer_notes`: Optional rationale for audit trails.
- Updates `reviewed_at` and `reviewer_id`.

---

## 3. Program Taxonomy Coverage Calculation

Program coverage is calculated dynamically over approved course mappings:
$$\text{Overall Coverage Pct} = \min\left(100.0, \text{round}\left(\frac{|\mathcal{S}_{\text{approved}}|}{|\mathcal{T}_{\text{canonical}}|} \times 100, 1\right)\right)$$

Where:
- $\mathcal{S}_{\text{approved}}$ is the set of unique canonical skills covered by approved mappings across all courses in the academic program.
- $\mathcal{T}_{\text{canonical}}$ is the complete set of 529 skills in the SKILLORA taxonomy.

### Categorical Breakdown
Coverage is decomposed across canonical skill categories (e.g., `languages_frameworks`, `cloud_devops`, `databases`, `ai_ml`, `security`, `soft_skills`):
$$\text{Category Coverage Pct}_c = \text{round}\left(\frac{|\mathcal{S}_{\text{approved}} \cap \mathcal{T}_c|}{|\mathcal{T}_c|} \times 100, 1\right)$$

---

## 4. Empirical Curriculum-to-Market Gap Analyzer (Task F)

Unlike theoretical curriculum comparisons, SKILLORA benchmarks academic programs against **real job postings actively stored in PostgreSQL**.

### Algorithm
1. **Job Sampling**:
   - Queries `Job` records matching `target_role` (e.g., "Cloud Architect", "Software Engineer").
   - If fewer than `min_jobs_sample` match the exact title, falls back to role keyword or industry search.
   - Extracts associated `JobRequirement` records.
2. **Market Skill Demand Aggregation**:
   - Groups requirements by `canonical_id`.
   - Computes demand frequency $f_s = \frac{N_{\text{jobs with } s}}{N_{\text{total sample jobs}}}$.
   - Classifies requirement importance: `critical` (required across $> 40\%$ of jobs) or `important` ($20\%-40\%$).
3. **Gap Detection**:
   - Queries all approved canonical skills $\mathcal{S}_{\text{approved}}$ in the academic program.
   - **Critical Gaps**: High-demand market skills $s \in \text{Critical}$ where $s \notin \mathcal{S}_{\text{approved}}$.
   - **Important Gaps**: Preferred market skills $s \in \text{Important}$ where $s \notin \mathcal{S}_{\text{approved}}$.
   - **Foundational Prerequisites**: Prerequisite nodes for critical gaps identified via DAG ancestor traversal.
   - **Curriculum Surplus**: Approved skills taught in the program that appear in $< 10\%$ of sampled market jobs (often specialized, emerging, or niche competencies).
4. **Market Alignment Score**:
   $$\text{Score} = \text{round}\left(\frac{|\text{Market Required} \cap \mathcal{S}_{\text{approved}}|}{|\text{Market Required}|} \times 100, 1\right)$$
5. **Actionable Recommendations**:
   - Formulates specific, constructive guidance (e.g., "Integrate container orchestration (Kubernetes) into CS-401 lab curriculum to address a 75% market demand gap.").
   - Includes mandatory methodological disclaimer: "Curriculum gap analysis benchmarks active job postings. It reflects market alignment, not accreditation validity or pedagogical merit."

