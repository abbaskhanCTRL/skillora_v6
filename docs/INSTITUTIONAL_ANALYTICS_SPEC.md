# SKILLORA V6 — Institutional Analytics & Workforce Intelligence Specification (Phase 7)

## 1. Overview & Privacy Principles

Institutional analytics in SKILLORA V6 deliver workforce insights to university leaders, department chairs, and career advisors while enforcing strict privacy-preservation thresholds. Small-cell suppression and minimum cohort sizes are applied to reduce disclosure risk. This does not provide a formal mathematical differential privacy guarantee.

### Guiding Principles:
1. **Zero Raw PII Exposure in Aggregate Views**: Analytics endpoints return aggregated distributions and percentages, never student names, emails, or personal identifiers.
2. **Small-Cell Suppression ($< 5$)**: Any frequency cell with fewer than 5 observations is suppressed to prevent identity re-identification by deduction.
3. **Minimum Cohort Size ($n \ge 10$)**: Cohort skill analytics and cross-cohort heatmaps require at least 10 active, consented candidates.
4. **Placement Protection Threshold ($n \ge 30$)**: Placement rates, interview rates, and offer statistics require at least 30 active research-consented students before any distribution is reported.

---

## 2. Cohort Skill Distribution & Heatmap (Task G)

### Small-Cell Suppression Algorithm
When aggregating skills across a cohort:
```python
if count < InstitutionalAnalyticsService.SUPPRESSION_THRESHOLD:  # 5
    suppressed_count += 1
    continue  # Omit cell value or mark is_suppressed = True
```

### Cross-Cohort Matrix Format
The heatmap endpoint `GET /api/v1/institutions/{org_id}/cohorts/heatmap` generates a 2D matrix:
- **Rows**: Academic Cohorts within the organization.
- **Columns**: Top high-frequency canonical skills across the institution.
- **Cells**:
  - If `count >= 5`: `coverage_pct` ($\%$) and `student_count`.
  - If `count < 5`: `is_suppressed = True`, `coverage_pct = 0.0`, `student_count = 0`.

---

## 3. Career Advisor Workspace & Encrypted Notes (Task H)

### Scoped Profile Delivery
When an authorized advisor queries a student's profile, the backend filters the response strictly by the candidate's active consent scopes:
```python
return {
    "student_id": student.id,
    "student_name": student.full_name,
    "student_email": student.email,
    "consented_scopes": share.share_scopes,
    "headline": profile.headline if "profile" in share.share_scopes else None,
    "target_role": profile.target_role if "profile" in share.share_scopes else None,
    "verified_skills": skills if "skills" in share.share_scopes else [],
    "roadmap_items": roadmaps if "roadmaps" in share.share_scopes else [],
    "evidence_summary": summary if "evidence_summary" in share.share_scopes else None,
}
```

### Cryptographic Storage of Advisor Notes
Advisor observations and guidance notes are encrypted before writing to PostgreSQL storage using AES-256:
- Implemented via `PgpEncryptedText(secret_key)` in SQLAlchemy.
- Verification in database storage: Direct SQL `SELECT note_text FROM advisor_notes` reveals PGP-armored ciphertext:
  `-----BEGIN PGP MESSAGE-----\nVersion: ...\n...\n-----END PGP MESSAGE-----`
- Plaintext is decrypted transparently only when retrieved by an authorized session with an authenticated staff token.

---

## 4. Consented Placement & Outcome Intelligence (Task J)

### The $n \ge 30$ Protection Gate
Placement and outcome analytics aggregate self-reported candidate application milestones:
- Applied
- Screening
- Interviewing
- Offered
- Accepted
- Rejected

If the number of distinct opted-in candidates $N_{\text{consented}} < 30$:
```json
{
  "status": "insufficient_sample_size",
  "privacy_suppression": true,
  "reason": "SAMPLE_SIZE_BELOW_THRESHOLD",
  "sample_size": 12,
  "minimum_required_cohort_size": 30,
  "protection_disclosure": "Cohort size (n < 30) requires suppression to prevent statistical re-identification.",
  "message": "Placement analytics require at least 30 distinct candidates with active research consent. Currently 12 enrolled."
}
```

If $N_{\text{consented}} \ge 30$:
- Reports: `descriptive_interview_rate_pct`, `descriptive_offer_rate_pct`, `status_breakdown`.
- Mandatory disclaimer: "All outcome figures represent self-reported candidate applications. Statistics are purely descriptive and do NOT establish educational causality or predict individual employment outcomes."

---

## 5. Institutional Reporting & Exports (Task K)

The platform supports programmatic and download endpoints for 3 standard reports:
1. `curriculum_gap`: Course code, critical gaps, important gaps, market alignment score, and recommendations.
2. `skill_coverage`: Category breakdown, total covered skills, total taxonomy skills, and coverage percentage.
3. `cohort_analysis`: Cohort ID, name, enrollment year, total skills analyzed, and suppressed cell count.

Available in two formats:
- **JSON**: Full hierarchical tree with metadata, calculation timestamp, and limitations disclaimer.
- **RFC-4180 CSV**: Flat tabular representation suitable for import into Excel, R, SPSS, or institutional ERP systems.

