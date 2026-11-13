# Skillora System Limitations & Responsible-Use Boundaries
**Document Version:** 1.0.0 (October 2026)  
**Mandatory Reading:** In accordance with Honesty Rule H6 and Project Specification Section 15.

---

## The 15 Explicit System Limitations

1. **Scoring Weights are Engineering Design Choices, Not Empirical Laws**  
   The 5-D weights ($0.35, 0.30, 0.15, 0.10, 0.10$) and proficiency damping factor ($\alpha = 0.40$) are reasoned engineering choices. They are not parameters learned from real hiring datasets and must remain frozen until statistically sufficient consented outcome data accumulates.

2. **Self-Reported Proficiency is Inherently Gameable**  
   Self-ratings can be inflated by candidates. Skillora enforces the $c=0$ ceiling invariant ($c_{\text{eff}} = 0$ for unevidenced skills), ensuring self-ratings can only down-weight or preserve credit that resume evidence already supports.

3. **Gold Labels Rely on Generator Ground Truth & LLM-Assisted Labels**  
   Evaluation gold sets are generated via reproducible synthetic generation and deterministic rubrics. Real-world human spot-checking is provided as a template (`eval/gold/spot_check.csv`), but Cohen's kappa remains unmeasured until human panels review it.

4. **No Real-User or Real-Employment Clinical Validation**  
   Skillora has been rigorously verified via unit, integration, and synthetic evaluation suites (E1–E11). However, real-user longitudinal studies demonstrating career mobility impact have not been conducted.

5. **Synthetic Resumes are Easier than Real-World Resumes**  
   Synthetic resumes in `data/samples/sample_resumes.json` have clean Markdown/text section headers. Real-world resumes contain irregular formatting, graphic elements, tables, and creative layouts that yield lower parsing recall.

6. **Historical Datasets May Carry Latent Market Biases**  
   Public job datasets reflect historical hiring practices and geography-specific biases that may not generalize across global markets or modern emerging roles.

7. **Live Provider Regional Coverage Limits**  
   Keyless integrations (e.g. Arbeitnow) predominantly index European and remote software engineering roles. Coverage for other domains or geographic regions requires additional API keys.

8. **Document Parsing Vulnerability to Scanned Images & Multi-Column Tables**  
   When PyMuPDF encounters low-character-density scanned documents, extraction quality degrades. Tesseract OCR is triggered as a fallback, but low-contrast scans will honestly emit `NEEDS_OCR` or `EXTRACTION_LOW_CONFIDENCE`.

9. **Taxonomy Incompleteness for Niche & Emerging Skills**  
   Even extensive taxonomies (ESCO, O*NET, and Skillora's seed taxonomy) lag rapid technological shifts (e.g. newly introduced framework versions or hyper-specialized libraries).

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

