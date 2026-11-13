# Skillora System Limitations & Responsible-Use Boundaries
**Document Version:** 2.0.0 (Phase 6 Final Release — 2026-11-12)  
**Mandatory Reading:** In accordance with Honesty Rule H6 and Project Specification Section 15.

---

## The Explicit System Limitations

1. **Scoring Weights are Engineering Design Choices, Not Empirical Laws**  
   The 5-D weights ($0.35, 0.30, 0.15, 0.10, 0.10$) and proficiency damping factor ($\alpha = 0.40$) are reasoned engineering choices. They are not parameters learned from real hiring datasets and must remain frozen until statistically sufficient consented outcome data accumulates.

2. **Self-Reported Proficiency is Inherently Gameable**  
   Self-ratings can be inflated by candidates. Skillora enforces the $c=0$ ceiling invariant ($c_{\text{eff}} = 0$ for unevidenced skills), ensuring self-ratings can only down-weight or preserve credit that resume evidence already supports.

3. **Gold Labels Rely on Generator Ground Truth & LLM-Assisted Labels**  
   Evaluation gold sets are generated via reproducible synthetic generation and deterministic rubrics. Real-world human spot-checking is provided as a template (`eval/gold/spot_check.csv`), but Cohen's kappa remains unmeasured until human panels review it.

4. **No Real-User or Real-Employment Clinical Validation**  
   Skillora has been rigorously verified via unit, integration, and synthetic evaluation suites (E1–E13). However, real-user longitudinal studies demonstrating career mobility impact have not been conducted.

5. **Synthetic Resumes are Easier than Real-World Resumes**  
   Synthetic resumes in `data/samples/sample_resumes.json` have clean Markdown/text section headers. Real-world resumes contain irregular formatting, graphic elements, tables, and creative layouts that yield lower parsing recall.

6. **Historical Datasets May Carry Latent Market Biases**  
   Public job datasets reflect historical hiring practices and geography-specific biases that may not generalize across global markets or modern emerging roles.

7. **Live Provider Regional Coverage Limits**  
   Keyless integrations (e.g. Arbeitnow, Remotive) predominantly index European and remote software engineering roles. Coverage for other domains or geographic regions requires additional feeds.

8. **Document Parsing Vulnerability to Scanned Images & Multi-Column Tables**  
   When PyMuPDF encounters low-character-density scanned documents, extraction quality degrades. Tesseract OCR is triggered as a fallback, but low-contrast scans will honestly emit `NEEDS_OCR` or `EXTRACTION_LOW_CONFIDENCE`.

9. **Taxonomy Incompleteness for Niche & Emerging Skills**  
   Even extensive taxonomies (ESCO, O*NET, and Skillora's expanded `529`-skill taxonomy) lag rapid technological shifts (e.g. newly introduced framework versions or hyper-specialized libraries).

10. **Semantic Cosine Similarity Does Not Measure Human Competence**  
    A high cosine embedding score indicates textual co-occurrence and topical proximity, not operational skill mastery. Furthermore, $S_{\text{semantic}}$ is intrinsically correlated with $S_{\text{skill}}$.

11. **Demand Forecasts Do Not Guarantee Future Employment or Salaries**  
    Holt linear forecasts project smoothed historical trends. They cannot anticipate macro-economic disruptions, technological obsolescence, or regulatory shifts.

12. **Fairness Counterfactuals are Diagnostics, Not Proof of Global Fairness**  
    Passing demographic name, pronoun, and institution counterfactual tests ($|\Delta R| = 0.0$) proves that the scoring function is invariant to protected attributes. It does not prove the absence of systemic bias in labor markets or candidate resumes.

13. **Probability Calibration Dependent on Evaluation Split**  
    Platt scaling models probability of meeting job-specific relevance criteria on held-out gold test sets. It is never a hiring probability or employer prediction.

14. **Passing Tests Does Not Equal "Production-Ready" Enterprise Deployment**  
    Consistent with Honesty Rule H6: verified code in local development indicates software correctness, not fault-tolerant multi-region cloud resilience under enterprise scale.

15. **Advisory Decision-Support Only**  
    Skillora provides feedback and gap intelligence for job seekers. It must never be used by employers to automate candidate rejection, filter applicants out of consideration, or infer eligibility.

16. **Practice Skill Assessments & Self-Submitted Project Evidence**  
    In-app skill validation quizzes (`SkillAssessmentAttempt`, `is_validated_exam=False`) are curated formative practice checks scored by deterministic rubrics — they are not proctored examinations or accredited professional certifications. Similarly, completed project evidence stored in `candidate_projects` (`CandidateProjectProgress`) reflects self-submitted portfolio claims.

17. **Source-Grounded Tailored Resumes & Optional Local Copilot Phrasing**  
    Tailored resume drafts reorganize existing verified candidate evidence and flag missing target skills explicitly; candidates must review every draft before external submission. Career Copilot operates deterministically over stored DB records when Ollama is unavailable rather than calling external paid LLM APIs.

18. **Phase 4 & Phase 5 Governance, Scaling & Benchmark Disclosures**  
    - Offline evaluations E1–E6 and E8–E10 run against deterministic synthetic generator corpora (`is_synthetic=true` labeled in `eval/results/*.json`), and `db_market_trends_rows=0` means E9 uses synthetic series rather than multi-month stored trend snapshots.  
    - Aggregate outcome analytics in `/admin/outcomes/analytics` remain gated (`insufficient_sample_size`) until at least `30` unique opted-in real candidates record research-consented outcomes.  
    - Recruiter consent sharing intentionally excludes raw resume files, unverified contact PII, and free-form resume text (`raw_resume_excluded=true`), presenting strictly advisory 5-D compatibility indicators and verified/skill-gap summaries.  
    - Single-process `SlidingWindowRateLimiter` (`app/core/rate_limit.py`) applies per API worker process; multi-replica production clusters require external Redis/PostgreSQL coordination.

19. **Phase 6 Advanced Intelligence & Ecosystem Boundaries**  
    - **Freshness Decay Heuristics:** Evidence Graph decay follows an exponential decay model ($w(t) = e^{-\lambda \Delta t}$ with $\lambda = \ln(2) / 730$). This represents an engineering approximation of skill recency rather than an empirical cognitive curve.
    - **Multi-Horizon Strategy:** Multi-horizon career pathways are structural graph traversals over taxonomy adjacency and role clustering; they cannot predict corporate restructuring, regional recessions, or sudden hiring freezes.
    - **Adaptive Scenario Optimizer:** The greedy 0-1 Knapsack optimizer assumes independent skill learning curves; in reality, cross-domain skills (e.g. learning Python after knowing Java) may exhibit accelerated transfer.
    - **Portfolio Code Parsing:** GitHub repo topic and commit extraction analyzes public textual artifacts and repository metadata; it does not perform automated AST verification or code runtime verification.
    - **Continuous Learning Aggregation:** Continuous outcome learning calculates aggregated transition priors across opted-in cohorts under $k \ge 30$; it does not imply causal career impact.

20. **Phase 7 Institutional Boundaries & Responsible Use Disclosures**
    - **Curriculum Gap Analysis is Market-Referenced, Not Pedagogically Authoritative:** Benchmarking an academic curriculum against current job postings reflects alignment with active hiring demand; it is not an evaluation of academic rigor, theoretical depth, or educational accreditation validity.
    - **Syllabus Skill Extraction Requires Human Review:** AI extraction from syllabi identifies potential topic mentions with confidence scores; it must always be reviewed and approved by qualified faculty before curriculum decisions or coverage calculations are formalized.
    - **Non-Admissions and Non-Elimination Boundary:** Institutional analytics, cohort heatmaps, and advisor notes are strictly student development and academic planning tools. They must never be used to rank applicants for university admissions, assign grades, dismiss students from academic programs, or automate candidate rejection.
    - **Small-Cell Suppression & Differencing Limits:** Small-cell suppression ($< 5$ candidates) and cohort size gates ($n \ge 10$, placement $n \ge 30$) reduce identity disclosure risk in aggregate views; however, they do not provide a formal mathematical $(\epsilon, \delta)$-differential privacy guarantee. In scenarios where multiple overlapping cohorts are queried, theoretical differencing attacks remain possible.
    - **Production Disaster Recovery (RTO/RPO) NOT_ESTABLISHED:** The measured 0.72s dump and 2.14s restore times apply strictly to the small 5.3 MB local PostgreSQL container. Enterprise multi-region disaster recovery, offsite replication, and failover runbooks have not been tested in live cloud infrastructure; production RTO and RPO are officially `NOT_ESTABLISHED`.
    - **Workload-Specific Latency Profiles:** Broad claims of "sub-200ms across all endpoints" are inaccurate. While in-memory health checks achieve p95 latencies of 22–33 ms at 1,300+ req/s, authenticated database queries exhibit p95 latencies between 266 ms and 754 ms, and synchronous NLP embedding generation (`POST /jobs/manual`) achieves p95 of ~11.35 seconds on 8-core CPU hardware.
    - **AES-256 Storage of Advisor Notes:** Encrypted notes protect confidential advisor records in PostgreSQL storage against database volume theft; however, any authenticated user with an authorized advisor session can view decrypted notes intended for their role. Institutions must govern account credentials and access policies accordingly.
