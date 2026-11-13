# SKILLORA SPECIFICATION INVARIANTS (spec/invariants.md)
Each invariant has a stable ID (INV-001..INV-020). Tests, audit scripts, and verifier sessions validate these continuously.

| Invariant ID | Category | Rule Formulation | Governing Section |
|---|---|---|---|
| **INV-001** | Advisory Boundary | Readiness score is a job-specific compatibility indicator, NEVER a hiring probability or guarantee. Disclaimer mandatory in responses. | 0. ROLE, 4. API |
| **INV-002** | Scoring Safety | If base credit $c_i = 0$, effective credit $c_{\text{eff}} = 0$ for any $p \in [0, 100]$ (c=0 ceiling invariant). | 3.2 |
| **INV-003** | Monotonicity | Effective credit $c_{\text{eff}}$ is monotone non-decreasing in reported proficiency $p$ ($\frac{\partial c_{\text{eff}}}{\partial p} \ge 0$). | 3.2 |
| **INV-004** | Scope Isolation | Proficiency adjustment $g_i$ modifies ONLY $S_{\text{skill}}$ and $S_{\text{semantic}}$. $S_{\text{critical}}$, $S_{\text{exp}}$, and $S_{\text{market}}$ use evidence-only $c_i$. | 3.2 |
| **INV-005** | Mathematical Normalization | Core weights ($0.35, 0.30, 0.15, 0.10, 0.10$) must sum to exactly 1.0 at startup. | 3. SCORING |
| **INV-006** | Missing-Data Policy | Empty denominators (no requirements, empty Q, no dates) yield status `unavailable`, NEVER 0 or 100. | 3.4 |
| **INV-007** | Withheld Score | If $S_{\text{skill}}$ or $S_{\text{critical}}$ is unavailable, overall readiness $R$ is withheld (status `unavailable`). | 3.4 |
| **INV-008** | Proficiency Gap State | If $p$ is unknown and $c > 0$, proficiency gap is represented as `UNKNOWN`, NEVER zero. | 3.6 |
| **INV-009** | Evidence Gap State | If $p$ is unknown and $c = 0$, gap size is exactly $1.0$ (evidence gap). | 3.6 |
| **INV-010** | Tenant Isolation | All Class C tenant tables must enforce `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY`. Default returns zero rows. | 1.2, 1.4 |
| **INV-011** | Definer Security | Pre-auth lookups are owned by `skillora_definer` with search_path `public, pg_temp`. EXECUTE revoked from PUBLIC. | 1.5 |
| **INV-012** | PII Encryption | `users.email`, `resumes.raw_text`, and `outcomes.comment` are stored encrypted via `pgp_sym_encrypt`. | 1.9 |
| **INV-013** | Database Integrity | SQLite is strictly prohibited everywhere, including tests. PostgreSQL is mandatory. | 1. FIXED STACK |
| **INV-014** | Simulation Parity | What-If simulation re-runs the SAME scoring engine in-memory with ZERO database mutations. $c_i=0$ remains 0. | 3.9 |
| **INV-015** | LLM Boundary | LLMs are restricted to optional text rephrasing; never used for arithmetic, scoring, evidence, or authorization. | 3.7, 4. AGENTS |
| **INV-016** | Audit Immutability | `audit_logs` is append-only. Database triggers raise exceptions on any UPDATE or DELETE attempt. | 1.11 |
| **INV-017** | Demographic Fairness | Candidate names, pronouns, institutions, and locations are excluded from scoring features. Mean $\|\Delta R\| < 1.0$. | 3.3, Phase 7 E6 |
| **INV-018** | Terminology Precision | Full-text search is named "PostgreSQL full-text ranking", NEVER BM25 unless a real BM25 engine is invoked. | Phase 3 |
| **INV-019** | Statistical Integrity | Percentages such as "appears in 84%" are emitted ONLY if computed from a dated snapshot with $N \ge 30$; else qualitative text. | 3.7, info 16 |
| **INV-020** | Anonymity Threshold | Admin cross-tenant aggregate analytics requires $k$-anonymity ($k \ge 5$). | 1.6, Phase 5 |

