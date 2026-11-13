"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  BriefcaseBusiness,
  Check,
  Lock,
  Plus,
  ShieldCheck,
  Trash2,
  UserCheck,
} from "lucide-react";
import { GlassEffect } from "@/components/ui/glass-effect";
import { apiRequest } from "@/lib/api";
import { useUiStore } from "@/lib/store";
import { Metric } from "@/components/app/screen-shared";

export type CandidateShareItem = {
  id: string;
  recruiter_user_id: string;
  shared_resources: string[];
  permission_scope: string;
  consent_version: string;
  status: string;
  is_active: boolean;
  expires_at?: string | null;
  revoked_at?: string | null;
  last_accessed_at?: string | null;
  notes?: string;
  created_at?: string | null;
};

const SHARE_SCOPES = [
  { key: "passport", label: "Skill Passport summary" },
  { key: "skills", label: "Verified & extracted skills" },
  { key: "analyses", label: "5-D job analyses" },
  { key: "gaps", label: "Skill gap explanations" },
  { key: "profile", label: "Headline & target role" },
] as const;

export function CandidateSharingPanel() {
  const [shares, setShares] = useState<CandidateShareItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusMessage, setStatusMessage] = useState("");
  const [recruiterEmail, setRecruiterEmail] = useState("");
  const [expiresDays, setExpiresDays] = useState(30);
  const [notes, setNotes] = useState("");
  const [selectedScopes, setSelectedScopes] = useState<string[]>([
    "passport",
    "skills",
    "analyses",
    "gaps",
  ]);
  const [submitting, setSubmitting] = useState(false);

  const loadShares = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const res = await apiRequest<{ shares?: CandidateShareItem[] }>("/shares");
      setShares(Array.isArray(res?.shares) ? res.shares : []);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load recruiter shares.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadShares();
  }, [loadShares]);

  const toggleScope = (scopeKey: string) => {
    setSelectedScopes((prev) =>
      prev.includes(scopeKey)
        ? prev.filter((item) => item !== scopeKey)
        : [...prev, scopeKey],
    );
  };

  const handleCreate = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!recruiterEmail.trim() || selectedScopes.length === 0) return;
    setSubmitting(true);
    setError("");
    setStatusMessage("");
    try {
      await apiRequest("/shares", {
        method: "POST",
        body: JSON.stringify({
          recruiter_email: recruiterEmail.trim(),
          shared_resources: selectedScopes,
          expires_in_days: Number(expiresDays) || 30,
          notes: notes.trim() || undefined,
        }),
      });
      setRecruiterEmail("");
      setNotes("");
      setStatusMessage(
        "Created time-limited recruiter share. Raw resume files and email remain private.",
      );
      await loadShares();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to share profile.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleRevoke = async (shareId: string) => {
    setError("");
    setStatusMessage("");
    try {
      await apiRequest(`/shares/${encodeURIComponent(shareId)}/revoke`, {
        method: "POST",
      });
      setStatusMessage("Share consent revoked immediately.");
      await loadShares();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to revoke share.");
    }
  };

  return (
    <GlassEffect style={{ padding: "1.25rem", marginTop: "1rem" }}>
      <div className="panel-heading">
        <div>
          <span className="eyebrow">CONSENT-BASED RECRUITER SHARING</span>
          <h2 style={{ margin: "0.2rem 0" }}>
            Share scoped skill evidence with a recruiter
          </h2>
          <p className="panel-caption" style={{ margin: 0 }}>
            Recruiters receive only the scopes selected below for advisory
            review. Raw uploaded resume text, file downloads, and raw emails
            are never exposed.
          </p>
        </div>
      </div>

      {statusMessage && (
        <p className="form-success inline-status" role="status">
          <Check size={14} /> {statusMessage}
        </p>
      )}
      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}

      <form
        onSubmit={(e) => void handleCreate(e)}
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
          gap: "0.85rem",
          marginTop: "0.9rem",
        }}
      >
        <label style={{ display: "flex", flexDirection: "column", gap: "0.35rem" }}>
          Recruiter account email
          <input
            type="email"
            required
            placeholder="recruiter@example.com"
            value={recruiterEmail}
            onChange={(e) => setRecruiterEmail(e.target.value)}
          />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "0.35rem" }}>
          Expiry window (days)
          <input
            type="number"
            min={1}
            max={180}
            value={expiresDays}
            onChange={(e) => setExpiresDays(Number(e.target.value) || 30)}
          />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: "0.35rem" }}>
          Optional context note
          <input
            type="text"
            maxLength={500}
            placeholder="e.g. Sharing for Senior Platform Engineer loop"
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
        </label>
        <div
          style={{
            gridColumn: "1 / -1",
            display: "flex",
            gap: "0.55rem",
            flexWrap: "wrap",
            alignItems: "center",
          }}
        >
          {SHARE_SCOPES.map((sc) => {
            const checked = selectedScopes.includes(sc.key);
            return (
              <label
                key={sc.key}
                className="chip"
                style={{ cursor: "pointer", display: "inline-flex", gap: "0.4rem", alignItems: "center" }}
              >
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() => toggleScope(sc.key)}
                />
                <span>{sc.label}</span>
              </label>
            );
          })}
        </div>
        <div>
          <button
            type="submit"
            className="btn btn-primary"
            disabled={submitting || !recruiterEmail.trim() || selectedScopes.length === 0}
          >
            <Plus size={14} /> {submitting ? "Sharing…" : "Grant read-only share"}
          </button>
        </div>
      </form>

      <div style={{ marginTop: "1.1rem" }}>
        <span className="eyebrow">ACTIVE & PAST SHARES</span>
        {loading ? (
          <p className="panel-caption">Loading shares…</p>
        ) : shares.length === 0 ? (
          <p className="panel-caption">
            You have not shared your compatibility bundle with any recruiter yet.
          </p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "0.65rem", marginTop: "0.5rem" }}>
            {shares.map((sh) => (
              <div
                key={sh.id}
                style={{
                  padding: "0.75rem 0.9rem",
                  borderRadius: "10px",
                  border: "1px solid rgba(255,255,255,0.08)",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: "0.65rem",
                }}
              >
                <div>
                  <strong style={{ display: "block" }}>
                    Share #{sh.id.slice(0, 8)} ·{" "}
                    <span className="chip">{sh.status.toUpperCase()}</span>
                  </strong>
                  <small style={{ opacity: 0.8 }}>
                    Scopes: {(sh.shared_resources || []).join(", ")} · Expires:{" "}
                    {sh.expires_at ? sh.expires_at.slice(0, 10) : "—"}
                    {sh.notes ? ` · ${sh.notes}` : ""}
                  </small>
                </div>
                {sh.is_active && (
                  <button
                    type="button"
                    className="btn btn-ghost danger-link"
                    onClick={() => void handleRevoke(sh.id)}
                  >
                    <Trash2 size={14} /> Revoke share
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </GlassEffect>
  );
}

type RecruiterCandidateSummary = {
  share_id: string;
  candidate_user_id: string;
  display_name: string;
  headline?: string | null;
  target_role?: string | null;
  shared_resources: string[];
  expires_at?: string | null;
  skill_count: number;
  top_skills: string[];
  latest_readiness?: number | null;
};

type RecruiterCandidateDetail = {
  share_id: string;
  display_name: string;
  headline?: string | null;
  target_role?: string | null;
  experience_years?: number | null;
  shared_resources: string[];
  expires_at?: string | null;
  skills: Array<{
    skill_name: string;
    proficiency: number;
    section: string;
    confidence: number;
  }>;
  latest_analysis?: {
    id: string;
    readiness_raw?: number | null;
    skill_score?: number;
    critical_score?: number;
    semantic_score?: number;
    experience_score?: number;
    market_score?: number;
  } | null;
  gaps: Array<{
    skill_name: string;
    status: string;
    is_critical: boolean;
    reason_code?: string | null;
  }>;
  review_notes: Array<{
    id: string;
    job_id?: string | null;
    advisory_summary: string;
    interview_focus: string[];
    notes: string;
    created_at?: string | null;
  }>;
  disclaimer?: string;
};

type RecruiterJob = {
  id: string;
  title: string;
  company: string;
  location?: string | null;
  years_required?: number | null;
};

type RecruiterCompareResult = {
  share_id: string;
  candidate_display_name: string;
  job: RecruiterJob;
  readiness_indicator: number;
  dimensions: Array<{
    key: string;
    label: string;
    weight: number;
    value?: number | null;
    status?: string;
  }>;
  matched_skills: Array<{
    skill_name: string;
    importance: string;
    candidate_proficiency: number;
    expected_level: number;
  }>;
  skill_gaps: Array<{
    skill_name: string;
    importance: string;
    expected_level: number;
    reason: string;
  }>;
  interview_focus: string[];
  decision_support_disclaimer: string;
};

export function RecruiterScreen() {
  const role = useUiStore((state) => state.role);
  const allowed = role === "recruiter" || role === "admin";
  const [candidates, setCandidates] = useState<RecruiterCandidateSummary[]>([]);
  const [jobs, setJobs] = useState<RecruiterJob[]>([]);
  const [selectedShareId, setSelectedShareId] = useState<string>("");
  const [detail, setDetail] = useState<RecruiterCandidateDetail | null>(null);
  const [selectedJobId, setSelectedJobId] = useState<string>("");
  const [compare, setCompare] = useState<RecruiterCompareResult | null>(null);
  const [advisorySummary, setAdvisorySummary] = useState("");
  const [reviewNotesText, setReviewNotesText] = useState("");
  const [loading, setLoading] = useState(true);
  const [comparing, setComparing] = useState(false);
  const [savingNote, setSavingNote] = useState(false);
  const [error, setError] = useState("");
  const [statusMessage, setStatusMessage] = useState("");

  const loadWorkspace = useCallback(async () => {
    if (!allowed) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [candRes, jobsRes] = await Promise.all([
        apiRequest<{ candidates?: RecruiterCandidateSummary[] }>(
          "/recruiter/candidates",
        ),
        apiRequest<{ jobs?: RecruiterJob[] } | RecruiterJob[]>(
          "/recruiter/jobs",
        ),
      ]);
      const candList = Array.isArray(candRes?.candidates)
        ? candRes.candidates
        : [];
      const jobList = Array.isArray(jobsRes)
        ? jobsRes
        : Array.isArray(jobsRes?.jobs)
          ? jobsRes.jobs
          : [];
      setCandidates(candList);
      setJobs(jobList);
      if (candList[0]?.share_id && !selectedShareId) {
        setSelectedShareId(candList[0].share_id);
      }
      if (jobList[0]?.id && !selectedJobId) {
        setSelectedJobId(jobList[0].id);
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load shared candidate workspace.",
      );
    } finally {
      setLoading(false);
    }
  }, [allowed, selectedJobId, selectedShareId]);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const loadDetail = useCallback(async (shareId: string) => {
    if (!shareId) {
      setDetail(null);
      return;
    }
    setError("");
    try {
      const res = await apiRequest<RecruiterCandidateDetail>(
        `/recruiter/candidates/${encodeURIComponent(shareId)}`,
      );
      setDetail(res);
      setCompare(null);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load consented candidate bundle.",
      );
    }
  }, []);

  useEffect(() => {
    if (selectedShareId && allowed) {
      void loadDetail(selectedShareId);
    }
  }, [allowed, loadDetail, selectedShareId]);

  const runAdvisoryCompare = async () => {
    if (!selectedShareId || !selectedJobId) return;
    setComparing(true);
    setError("");
    try {
      const res = await apiRequest<RecruiterCompareResult>(
        "/recruiter/compare",
        {
          method: "POST",
          body: JSON.stringify({
            share_id: selectedShareId,
            job_id: selectedJobId,
          }),
        },
      );
      setCompare(res);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to compare against job.",
      );
    } finally {
      setComparing(false);
    }
  };

  const saveReviewNote = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!selectedShareId || !advisorySummary.trim()) return;
    setSavingNote(true);
    setError("");
    setStatusMessage("");
    try {
      await apiRequest(
        `/recruiter/candidates/${encodeURIComponent(selectedShareId)}/notes`,
        {
          method: "POST",
          body: JSON.stringify({
            job_id: selectedJobId || undefined,
            advisory_summary: advisorySummary.trim(),
            interview_focus: compare?.interview_focus ?? [],
            notes: reviewNotesText.trim() || undefined,
          }),
        },
      );
      setAdvisorySummary("");
      setReviewNotesText("");
      setStatusMessage("Saved advisory interview review note.");
      await loadDetail(selectedShareId);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to save review note.",
      );
    } finally {
      setSavingNote(false);
    }
  };

  if (!allowed) {
    return (
      <GlassEffect className="guard-panel" style={{ padding: "1.5rem" }}>
        <Lock size={22} />
        <span className="eyebrow">ACCESS CONTROL · 403</span>
        <h1>Recruiter role required</h1>
        <p>
          Signed-in recruiters and admins can review candidates who have
          explicitly granted time-limited consent shares.
        </p>
      </GlassEffect>
    );
  }

  return (
    <>
      <div className="page-head">
        <div>
          <span className="eyebrow">CONSENT-BASED RECRUITER WORKSPACE</span>
          <h1>Shared candidate review & advisory fit.</h1>
          <p>
            Review only candidates who granted active consent shares. Raw
            resumes and private emails are withheld; all fit indicators are
            advisory decision support, not automated hiring predictions or
            rejections.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-ghost"
          onClick={() => void loadWorkspace()}
        >
          Refresh shares
        </button>
      </div>

      <div className="screen-metrics">
        <Metric
          label="ACTIVE SHARES"
          value={candidates.length}
          detail="Candidates currently consenting"
          accent="teal"
        />
        <Metric
          label="JOB BENCHMARKS"
          value={jobs.length}
          detail="Available target roles"
          accent="blue"
        />
        <Metric
          label="SELECTED SCOPES"
          value={detail?.shared_resources?.length ?? 0}
          detail="Consented resource categories"
          accent="purple"
        />
        <Metric
          label="DECISION MODE"
          value="ADVISORY"
          detail="Zero auto-rejection · Human review"
          accent="amber"
        />
      </div>

      {statusMessage && (
        <p className="form-success inline-status" role="status">
          <Check size={14} /> {statusMessage}
        </p>
      )}
      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}

      {loading ? (
        <GlassEffect style={{ padding: "1.25rem" }}>
          <p className="panel-caption">Loading consented candidate shares…</p>
        </GlassEffect>
      ) : candidates.length === 0 ? (
        <GlassEffect style={{ padding: "1.5rem" }}>
          <span className="eyebrow">NO SHARED CANDIDATES</span>
          <h2>No active candidate consent shares yet</h2>
          <p className="panel-caption">
            Candidates control sharing from their Skill Passport page and can
            revoke access at any time.
          </p>
        </GlassEffect>
      ) : (
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "minmax(260px, 340px) minmax(0, 1fr)",
            gap: "1rem",
            alignItems: "start",
          }}
        >
          <GlassEffect style={{ padding: "1rem" }}>
            <span className="eyebrow">CONSENTED CANDIDATES</span>
            <div
              style={{
                display: "flex",
                flexDirection: "column",
                gap: "0.6rem",
                marginTop: "0.75rem",
              }}
            >
              {candidates.map((cand) => {
                const selected = cand.share_id === selectedShareId;
                return (
                  <button
                    key={cand.share_id}
                    type="button"
                    onClick={() => setSelectedShareId(cand.share_id)}
                    style={{
                      textAlign: "left",
                      padding: "0.75rem",
                      borderRadius: "10px",
                      border: selected
                        ? "1px solid #2E5BFF"
                        : "1px solid rgba(255,255,255,0.08)",
                      background: selected
                        ? "rgba(46,91,255,0.14)"
                        : "rgba(255,255,255,0.02)",
                      cursor: "pointer",
                      color: "inherit",
                    }}
                  >
                    <strong style={{ display: "block" }}>
                      <UserCheck size={14} style={{ marginRight: "0.35rem" }} />
                      {cand.display_name}
                    </strong>
                    <small style={{ display: "block", opacity: 0.8 }}>
                      {cand.target_role || cand.headline || "Candidate dossier"}
                    </small>
                    <small style={{ display: "block", opacity: 0.65 }}>
                      {cand.skill_count} shared skills · Expires{" "}
                      {cand.expires_at ? cand.expires_at.slice(0, 10) : "—"}
                    </small>
                  </button>
                );
              })}
            </div>
          </GlassEffect>

          <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
            {detail && (
              <GlassEffect style={{ padding: "1.25rem" }}>
                <div className="panel-heading">
                  <div>
                    <span className="eyebrow">
                      SCOPED DOSSIER · {detail.shared_resources.join(" · ").toUpperCase()}
                    </span>
                    <h2>{detail.display_name}</h2>
                    <p className="panel-caption">
                      {detail.headline || detail.target_role || "Consented skill profile"}
                      {detail.experience_years != null
                        ? ` · ${detail.experience_years} yrs reported experience`
                        : ""}
                    </p>
                  </div>
                  <span className="chip">
                    <ShieldCheck size={13} /> Raw resume withheld
                  </span>
                </div>

                {detail.skills.length > 0 && (
                  <div style={{ marginTop: "0.85rem" }}>
                    <span className="eyebrow">CONSENTED SKILLS</span>
                    <div
                      style={{
                        display: "flex",
                        flexWrap: "wrap",
                        gap: "0.45rem",
                        marginTop: "0.45rem",
                      }}
                    >
                      {detail.skills.slice(0, 24).map((sk) => (
                        <span className="chip" key={`${sk.skill_name}-${sk.section}`}>
                          {sk.skill_name} ({Math.round(sk.proficiency)}%)
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                <div
                  style={{
                    marginTop: "1.1rem",
                    paddingTop: "1rem",
                    borderTop: "1px solid rgba(255,255,255,0.08)",
                    display: "flex",
                    flexWrap: "wrap",
                    gap: "0.75rem",
                    alignItems: "flex-end",
                  }}
                >
                  <label style={{ flex: "1 1 240px", display: "flex", flexDirection: "column", gap: "0.35rem" }}>
                    Compare against role benchmark
                    <select
                      value={selectedJobId}
                      onChange={(e) => setSelectedJobId(e.target.value)}
                    >
                      {jobs.map((job) => (
                        <option key={job.id} value={job.id}>
                          {job.title} — {job.company}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={comparing || !selectedJobId}
                    onClick={() => void runAdvisoryCompare()}
                  >
                    <BriefcaseBusiness size={14} />{" "}
                    {comparing ? "Computing 5-D fit…" : "Run advisory 5-D compare"}
                  </button>
                </div>
              </GlassEffect>
            )}

            {compare && (
              <GlassEffect style={{ padding: "1.25rem" }}>
                <span className="eyebrow">
                  ADVISORY 5-D COMPATIBILITY BENCHMARK · {compare.job.title.toUpperCase()}
                </span>
                <h2 style={{ margin: "0.25rem 0" }}>
                  Indicative compatibility: {compare.readiness_indicator}%
                </h2>
                <p className="panel-caption">{compare.decision_support_disclaimer}</p>
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
                    gap: "0.65rem",
                    marginTop: "0.85rem",
                  }}
                >
                  {compare.dimensions.map((dim) => (
                    <div
                      key={dim.key}
                      style={{
                        padding: "0.7rem",
                        borderRadius: "10px",
                        border: "1px solid rgba(255,255,255,0.08)",
                      }}
                    >
                      <small style={{ opacity: 0.75 }}>
                        {dim.label} ({Math.round(dim.weight * 100)}%)
                      </small>
                      <strong style={{ display: "block", fontSize: "1.15rem" }}>
                        {dim.value != null ? `${Math.round(dim.value)}%` : "—"}
                      </strong>
                    </div>
                  ))}
                </div>
                {compare.interview_focus.length > 0 && (
                  <div style={{ marginTop: "0.95rem" }}>
                    <span className="eyebrow">SUGGESTED INTERVIEW FOCUS</span>
                    <ul style={{ paddingLeft: "1.1rem", marginTop: "0.35rem" }}>
                      {compare.interview_focus.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </GlassEffect>
            )}

            {detail && (
              <GlassEffect style={{ padding: "1.25rem" }}>
                <span className="eyebrow">STRUCTURED INTERVIEW NOTES</span>
                <h3 style={{ margin: "0.25rem 0 0.65rem" }}>
                  Record advisory review feedback
                </h3>
                <form
                  onSubmit={(e) => void saveReviewNote(e)}
                  style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}
                >
                  <input
                    required
                    minLength={3}
                    placeholder="Concise advisory summary (e.g., Strong Python/SQL foundation; probe Kubernetes ops)"
                    value={advisorySummary}
                    onChange={(e) => setAdvisorySummary(e.target.value)}
                  />
                  <textarea
                    rows={2}
                    placeholder="Additional structured notes…"
                    value={reviewNotesText}
                    onChange={(e) => setReviewNotesText(e.target.value)}
                  />
                  <div>
                    <button
                      type="submit"
                      className="btn btn-primary"
                      disabled={savingNote || advisorySummary.trim().length < 3}
                    >
                      {savingNote ? "Saving…" : "Save review note"}
                    </button>
                  </div>
                </form>
                {detail.review_notes.length > 0 && (
                  <div style={{ marginTop: "1rem", display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                    {detail.review_notes.map((n) => (
                      <div
                        key={n.id}
                        style={{
                          padding: "0.65rem",
                          borderRadius: "8px",
                          border: "1px solid rgba(255,255,255,0.08)",
                        }}
                      >
                        <strong>{n.advisory_summary}</strong>
                        {n.notes && (
                          <p style={{ margin: "0.25rem 0 0", opacity: 0.8 }}>
                            {n.notes}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </GlassEffect>
            )}
          </div>
        </div>
      )}
    </>
  );
}

