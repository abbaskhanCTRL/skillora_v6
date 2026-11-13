# ADR-004: Non-Breaking AI/ML Version Lineage & Review-Only User Feedback

- **Status:** Accepted (2026-11-12)
- **Context:** Stored `Analysis` rows recorded only `scoring_version="1.0"`, omitting which embedding model, canonical taxonomy snapshot, extractor version, or prompt template produced historical outputs. Meanwhile, candidates had no dedicated persisted channel to report extraction false positives or recommendation misses.
- **Decision:** Add nullable/defaulted lineage columns (`embedding_model`, `taxonomy_version`, `extractor_version`, `prompt_version`, `config_hash`) to `analyses` so historical scores remain immutable and un-recomputed, and introduce a Class C RLS-protected `user_feedback` table (`POST /feedback`, `GET /feedback`) storing candidate/recruiter quality signals as `pending_review` — strictly prohibited from mutating global `skills` taxonomy automatically.
- **Consequences:**
  - Full audit trail across reports, exports, and admin metrics alongside governed human-reviewed taxonomy improvement data.

