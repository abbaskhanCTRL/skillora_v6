# SKILLORA V6 — Institutional Consent & Scoped Sharing Model (Phase 7)

## 1. Principles of Candidate Sovereignty

In SKILLORA V6, student data is **strictly owned and governed by the candidate**.
Organizations cannot unilaterally extract or view a candidate's resume, verified skill levels, career roadmaps, or outcome milestones without explicit, granular, time-delimited candidate consent.

### Core Guarantees:
1. **Explicit Opt-In**: Institutional data shares default to non-existent. No student is automatically shared upon cohort enrollment.
2. **Granular Resource Scoping**: Candidates select exactly which resource domains to share.
3. **Transparent Revocation**: Candidates can revoke consent at any moment via a single API call or UI button, instantly cutting off institutional access.
4. **Time-Limited Grants**: Optional expiration dates automatically transition shares to `expired` status.
5. **Full Audit Logging**: Every advisor view of a consented candidate profile is immutably recorded in `audit_logs`.

---

## 2. Resource Consent Scopes

| Scope Key | Display Label | Data Revealed to Institution | Data Kept Confidential |
|---|---|---|---|
| `skills` | Verified & Extracted Skills | Canonical skill IDs, display names, category, self-proficiency percentage, and verification source. | Raw resume PDF, unconfirmed extracted snippets. |
| `evidence_summary` | Verification Evidence Counts | Aggregate counts of resume evidence, verified assessments, and completed portfolio projects. | Raw code submissions, detailed assessment answer logs. |
| `roadmaps` | Learning Milestones | Active roadmap phase titles, milestone target skills, and completion flags. | Personal candidate notes, private bookmarks. |
| `analyses` | 5-D Match Summaries | Job match target titles, companies, and five-dimensional compatibility scores. | Raw employer application notes, private simulation logs. |
| `profile` | Candidate Headline | Headline, target career role, and preferred locations. | Personal contact details, home address, phone numbers. |

---

## 3. Consent Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> active: Candidate Grants Consent (POST /shares)
    active --> revoked: Candidate Revokes (POST /shares/{id}/revoke)
    active --> expired: Current Time > expires_at
    revoked --> [*]: Access Terminated
    expired --> [*]: Access Terminated
```

### Access Enforcement Behavior
When an advisor or institutional staff attempts to access a student's profile via:
`GET /api/v1/institutions/{org_id}/advisor/students/{student_id}/profile`:
1. The service queries `institutional_data_shares` for `organization_id = org_id`, `candidate_id = student_id`, and `status = 'active'`.
2. If no active record exists, the API immediately raises `403 Forbidden` (`detail="Student has not granted active profile consent to this institution."`).
3. If active consent exists, only fields corresponding to granted `share_scopes` are populated; unconsented fields return `null` or empty arrays.
4. An audit log entry is inserted under `tenant_id = org.tenant_id`:
   `action = "advisor.view_student_profile"`, `target_user_id = student_id`, `metadata = {"consented_scopes": [...]}`.

---

## 4. Immediate Revocation Invariant

Evaluation invariant test:
```python
# 1. Active share allows access
res1 = await client.get(f"/api/v1/institutions/{org_id}/advisor/students/{student_id}/profile", headers=advisor_token)
assert res1.status_code == 200

# 2. Candidate revokes share
rev = await client.post(f"/api/v1/institutions/shares/{share_id}/revoke", headers=student_token)
assert rev.status_code == 200

# 3. Subsequent advisor access is immediately rejected
res2 = await client.get(f"/api/v1/institutions/{org_id}/advisor/students/{student_id}/profile", headers=advisor_token)
assert res2.status_code == 403
```
Verified passing with zero cache delay in Evaluation E14.

