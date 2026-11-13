# Data Sheet: Skillora Datasets, Taxonomy & Governance
**Updated:** 2026-11-12 (Phase 6 Final Release)  
**Standards:** ESCO v1.1.1, O\*NET 28.0

---

## 1. Motivation
Skillora's datasets and ingestion pipeline support grounded canonical skill normalization, explainable candidate-job requirement matching, and strict provenance separation between historical, live public feed, manual, and synthetic evaluation corpora.

---

## 2. Verified Active Corpus & Taxonomy (PostgreSQL 16 `skillora_v5`)

- **Canonical Skill Taxonomy (`skills` table & `backend/data/taxonomy/skills.json`):**
  - **Canonical Skills:** `529` unique canonical IDs and names (`0` duplicates, `0` cycles).
  - **Aliases:** `735` conflict-free aliases (`0` collisions).
  - **Directed Graph Edges:** `263` validated prerequisite/related edges (`validate_taxonomy_skills()` passes).
  - **Core Benchmark Audit (`E7`):** `50/50` (`100.0%`) core seed skills mapped to both ESCO and O\*NET.
- **Ingested Job Catalog (`jobs` table: `761` total rows with `761/761` `pgvector(384)` embeddings indexed via HNSW `ix_jobs_embedding_hnsw`, `681` public `tenant_id IS NULL`, `12,252` `job_requirements` rows):**
  - `synthetic`: `500` benchmark postings from `backend/data/samples/sample_jobs.json` (`data_provenance="synthetic"`).
  - `historical`: `161` postings (`jobs_sample.csv` cleaned via `LocalCsvJobAdapter`).
  - `public_feed`: `14` live software postings ingested via keyless `RemotiveFeedAdapter` (`ArbeitnowFeedAdapter` also supported).
  - `manual`: `6` manual structured postings.
  - `market_trends`: `0` pre-aggregated rows (derived dynamically via SQL `GROUP BY` from `jobs` + `job_requirements`).
- **Human-in-the-Loop Governance Feedback (`user_feedback` / `user_feedback_records`, Class C RLS):** Candidate quality reports (`extraction`, `recommendation`, `matching`, `copilot`, `roadmap`) stored with `review_status="queued"` for operator review via `GET /api/v1/feedback/review-queue` without automated mutation of canonical `skills.json`.
- **Evaluation Benchmark Fixtures (`is_synthetic=true`):**
  - `backend/data/samples/sample_resumes.json`: `100` synthetic resumes (seed `42`, `1,111` ground-truth skills).
  - `backend/eval/gold/gold_pairs.json`: `500` candidate–job relevance pairs (`300` dev / `200` test; grades `{0: 292, 1: 114, 2: 94}`).

---

## 3. Privacy, Provenance, Encryption & Consent Governance
- Every ingested job tracks explicit `data_provenance`, SHA-256 `fingerprint`, and partial unique dedup constraints; missing salary bounds and `years_required` remain `NULL`.
- Sensitive PII columns (`User.email`, `Resume.raw_text`, `CareerOutcome.comment`, `RecruiterReviewNote.note_text`) use ORM-level `PgpEncryptedText` (`pgcrypto` symmetric AES-256), while uploaded resume files are stored encrypted on disk (`.enc` AES-256-GCM; `0` plaintext upload files remaining after Phase 4 backfill).
- Optional data uses (`ConsentRecord`: `research_outcomes`, `recruiter_sharing`) default to `false` (OFF), candidate outcomes track `is_synthetic=false`, and aggregate cohort analytics require at least `30` unique opted-in real candidates before unlocking.

---

## 4. Phase 6 Ecosystem & Multi-Modal Data Assets

- **Open Educational Resources Catalog (`educational_resources`, Class A):**
  - Curated foundational catalog of open-access educational platforms: MIT OpenCourseWare, Khan Academy, Coursera Free Audit, edX Free Audit, MDN Web Docs, YouTube Education.
  - Free of paywall redirects or hidden affiliate commercial obligations.
- **Portfolio & Artifact Repository (`portfolio_artifacts`, Class C RLS):**
  - Self-submitted project summaries, GitHub repository metadata (topics, commit digests, primary languages), and candidate-confirmed evidence nodes.
- **Evidence Graph History & Conflicts (`evidence_conflict_decisions`, `skill_history_events`, Class C RLS):**
  - Timestamped skill evidence events with freshness decay trajectory.
  - Quarantined contradiction events recording human resolution choices (e.g. beginner vs senior claims).
- **Outbound Webhook Delivery Telemetry (`webhook_delivery_logs`):**
  - System operational table recording endpoint URLs, event types, HMAC signatures, attempt timestamps, and HTTP response codes.
- **External Integration Secret Vault (`external_integration_tokens`, Class C RLS):**
  - Encrypted AES-256 storage for zero-cost integration credentials and webhook secrets.

---

## 5. Phase 7 Institutional Data Assets & Governance

- **Institutional Tenant Directory (`organizations`, `organization_memberships`):**
  - Institutional organizations (universities, colleges, training centers) with unique immutable `tenant_id` and role-mapped user memberships.
- **Academic Hierarchy Assets (`departments`, `academic_programs`, `cohorts`, `cohort_memberships`, Class C RLS):**
  - Institutional departments, degree tracks, and time-delimited student cohorts.
  - Student identifiers (Roll No / ID) and enrollment states (`active`, `graduated`, `withdrawn`, `on_leave`).
- **Curriculum & Syllabus Repositories (`courses`, `course_skill_mappings`, Class C RLS):**
  - Course catalog with credits, semester, course code, and official syllabus texts.
  - Human-in-the-loop review queue for AI-extracted skills with exact evidence snippets and extraction confidence scores.
- **Encrypted Guidance Notes (`advisor_notes`, Class C RLS):**
  - Confidential advisor guidance encrypted at rest via AES-256 (`PgpEncryptedText`). Storage contains PGP ciphertext; transparently decrypted only during authorized session reads.
- **Institutional Roadmap Templates (`institutional_roadmap_templates`, Class C RLS):**
  - Departmental learning roadmaps designed by faculty targeting specific high-demand career pathways.
- **Curriculum Gap Cache (`curriculum_gap_cache`, Class C RLS):**
  - Cached empirical benchmarks against active database job requirements with TTL expiration.
- **Bulk CSV Import Telemetry (`institutional_import_logs`, Class C RLS):**
  - Operational audit logs capturing uploader ID, filename, record count, successful count, and structured import error arrays.
