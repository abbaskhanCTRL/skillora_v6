"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import {
  ArrowRight,
  BadgeCheck,
  Check,
  Clock,
  Copy,
  Download,
  ExternalLink,
  FolderKanban,
  Play,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { GlassEffect } from "@/components/ui/glass-effect";
import { Metric } from "@/components/app/screen-shared";
import { apiDownload, apiMode, apiRequest } from "@/lib/api";
import { CandidateSharingPanel } from "@/components/app/screen-recruiter";
import { Phase6PassportExtensions } from "@/components/app/screen-phase6-ecosystem";

type ProjectItem = {
  project_id: string;
  title: string;
  difficulty: string;
  estimated_hours: number;
  summary: string;
  skills: string[];
  prerequisites: string[];
  deliverables: string[];
  rubric: string[];
  gap_skills_addressed: string[];
  gap_relevance_score: number | null;
  progress_status: "not_started" | "saved" | "in_progress" | "completed" | string;
  evidence_text: string | null;
  evidence_url: string | null;
  notes: string | null;
  evidence_category: string;
  evidence_disclaimer: string;
};

type ProjectsPayload = {
  analysis_id: string | null;
  has_gap_context: boolean;
  evidence_disclaimer: string;
  projects: ProjectItem[];
};

type PassportPayload = {
  schema_version?: string;
  generated_at?: string;
  raw_resume_excluded: boolean;
  included_sections: string[];
  available_sections: string[];
  disclaimer: string;
  evidence_counts: {
    resume_extracted_skills: number;
    user_confirmed_skills: number;
    assessment_attempts: number;
    projects_tracked: number;
    completed_milestones: number;
  };
  identity: {
    display_name?: string;
    headline?: string | null;
    career_summary?: string | null;
    experience_years?: number | null;
    experience_years_source?: string | null;
    preferred_locations?: string[];
  } | null;
  target_roles: {
    target_role?: string | null;
    target_career_path?: string | null;
    preferred_employment_type?: string | null;
    career_interests?: string[];
  } | null;
  resume_evidence: Array<{
    skill_name: string;
    proficiency?: number | null;
    confidence?: number | null;
    evidence_snippet?: string | null;
    evidence_type?: string;
  }>;
  confirmed_skills: Array<{
    skill_name: string;
    proficiency?: number | null;
    evidence_type?: string;
  }>;
  assessment_evidence: Array<{
    skill_name: string;
    score_pct?: number | null;
    measured_level?: number | null;
    passed?: boolean;
    content_origin?: string;
    completed_at?: string | null;
  }>;
  project_evidence: Array<{
    project_id: string;
    title: string;
    status: string;
    evidence_url?: string | null;
    evidence_text?: string | null;
    skills?: string[];
  }>;
  roadmap_milestones: Array<{
    id: string;
    title: string;
    target_skill?: string | null;
    phase_name?: string | null;
    completed_at?: string | null;
  }>;
  analyses_summary: Array<{
    analysis_id: string;
    target_role?: string | null;
    company?: string | null;
    compatibility_score?: number | null;
    partial?: boolean;
    created_at?: string | null;
  }>;
};

const PASSPORT_SECTION_LABELS: Record<string, string> = {
  identity: "Candidate identity",
  target_roles: "Target roles",
  resume_evidence: "Resume-extracted skills",
  confirmed_skills: "User-confirmed skills",
  assessment_evidence: "Practice assessment attempts",
  project_evidence: "Portfolio project evidence",
  roadmap_milestones: "Completed roadmap milestones",
  analyses_summary: "Saved compatibility analyses",
};

function PhaseHeader({
  eyebrow,
  title,
  description,
  action,
}: {
  eyebrow: string;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="screen-header">
      <div>
        <span className="eyebrow">
          <i />
          {eyebrow}
        </span>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {action && <div className="screen-header-action">{action}</div>}
    </div>
  );
}

export function ProjectsScreen() {
  const [data, setData] = useState<ProjectsPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState("");
  const [statusMessage, setStatusMessage] = useState("");
  const [evidenceText, setEvidenceText] = useState<Record<string, string>>({});
  const [evidenceUrl, setEvidenceUrl] = useState<Record<string, string>>({});

  const loadProjects = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const payload = await apiRequest<ProjectsPayload>(
        "/projects/recommendations",
      );
      setData(payload);
      const nextText: Record<string, string> = {};
      const nextUrl: Record<string, string> = {};
      for (const proj of payload.projects ?? []) {
        if (proj.evidence_text) nextText[proj.project_id] = proj.evidence_text;
        if (proj.evidence_url) nextUrl[proj.project_id] = proj.evidence_url;
      }
      setEvidenceText(nextText);
      setEvidenceUrl(nextUrl);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to load portfolio project recommendations.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadProjects();
  }, [loadProjects]);

  const handleSave = async (projectId: string, status = "saved") => {
    setBusyId(projectId);
    setStatusMessage("");
    try {
      await apiRequest(`/projects/${encodeURIComponent(projectId)}/save`, {
        method: "POST",
        body: JSON.stringify({
          analysis_id: data?.analysis_id ?? undefined,
          status,
        }),
      });
      setStatusMessage(`Updated project status to "${status}".`);
      await loadProjects();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save project.");
    } finally {
      setBusyId("");
    }
  };

  const handleSubmitEvidence = async (
    projectId: string,
    status: "in_progress" | "completed",
  ) => {
    setBusyId(projectId);
    setStatusMessage("");
    setError("");
    try {
      await apiRequest(`/projects/${encodeURIComponent(projectId)}/progress`, {
        method: "PATCH",
        body: JSON.stringify({
          status,
          analysis_id: data?.analysis_id ?? undefined,
          evidence_text: evidenceText[projectId] || undefined,
          evidence_url: evidenceUrl[projectId] || undefined,
        }),
      });
      setStatusMessage(
        status === "completed"
          ? "Saved portfolio artifact as project_evidence (not an external certification)."
          : "Marked project as in progress.",
      );
      await loadProjects();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not update project evidence.",
      );
    } finally {
      setBusyId("");
    }
  };

  const projects = data?.projects ?? [];
  const completedCount = projects.filter(
    (p) => p.progress_status === "completed",
  ).length;
  const activeCount = projects.filter(
    (p) => p.progress_status === "in_progress" || p.progress_status === "saved",
  ).length;

  return (
    <>
      <PhaseHeader
        eyebrow="PORTFOLIO PROJECTS"
        title="Build proof against your real gaps."
        description={
          data?.evidence_disclaimer ??
          "Gap-aligned portfolio builds store self-submitted project_evidence and are distinct from verified skill scores."
        }
        action={
          <Link href="/passport" className="btn btn-ghost">
            View skill passport <ArrowRight size={14} />
          </Link>
        }
      />

      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}
      {statusMessage && (
        <p className="inline-status" role="status">
          {statusMessage}
        </p>
      )}

      <div className="screen-metrics">
        <Metric
          label="CURATED PROJECTS"
          value={projects.length}
          detail={
            data?.has_gap_context
              ? "Ranked against your latest skill gap analysis"
              : "Run a role analysis for gap-based ranking"
          }
          accent="blue"
        />
        <Metric
          label="ACTIVE / SAVED"
          value={activeCount}
          detail="Bookmarked or in-progress builds"
          accent="amber"
        />
        <Metric
          label="EVIDENCE ATTACHED"
          value={completedCount}
          detail="Tagged strictly as project_evidence"
          accent="teal"
        />
        <Metric
          label="VERIFICATION STATUS"
          value="UNVERIFIED"
          detail="Portfolio evidence is not an exam credential"
          accent="purple"
        />
      </div>

      {loading ? (
        <GlassEffect className="live-resource-state" role="status">
          <span className="eyebrow">LOADING PROJECTS</span>
          <p>Fetching gap-aligned portfolio recommendations…</p>
        </GlassEffect>
      ) : projects.length === 0 ? (
        <GlassEffect className="live-resource-state">
          <span className="eyebrow">NO PROJECTS RETURNED</span>
          <p>
            Run a compatibility analysis or paste a target job description to
            rank curated portfolio builds for your skill gaps.
          </p>
          <Link href="/analyzer" className="btn btn-primary">
            Analyze a job description <ArrowRight size={14} />
          </Link>
        </GlassEffect>
      ) : (
        <div style={{ display: "grid", gap: "1rem" }}>
          {projects.map((project) => (
            <GlassEffect key={project.project_id} style={{ padding: "1.25rem" }}>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  gap: "1rem",
                  flexWrap: "wrap",
                  alignItems: "flex-start",
                }}
              >
                <div>
                  <span className="eyebrow">
                    <FolderKanban size={12} /> {project.difficulty.toUpperCase()} ·{" "}
                    {project.estimated_hours}H ·{" "}
                    {project.progress_status.replaceAll("_", " ").toUpperCase()}
                  </span>
                  <h2 style={{ margin: "0.35rem 0" }}>{project.title}</h2>
                  <p style={{ opacity: 0.86, maxWidth: "72ch" }}>
                    {project.summary}
                  </p>
                </div>
                {project.gap_relevance_score !== null && (
                  <span className="chip">
                    Gap match {Math.round(project.gap_relevance_score)}%
                  </span>
                )}
              </div>

              <div
                style={{
                  display: "flex",
                  gap: "0.45rem",
                  flexWrap: "wrap",
                  marginTop: "0.75rem",
                }}
              >
                {project.gap_skills_addressed.map((skill) => (
                  <span className="chip active" key={`gap-${skill}`}>
                    Addresses gap: {skill}
                  </span>
                ))}
                {project.skills.map((skill) => (
                  <span className="chip" key={`skill-${skill}`}>
                    {skill}
                  </span>
                ))}
              </div>

              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
                  gap: "1rem",
                  marginTop: "1rem",
                }}
              >
                <div>
                  <span className="eyebrow">DELIVERABLES</span>
                  <ul style={{ marginTop: "0.4rem", paddingLeft: "1.1rem" }}>
                    {project.deliverables.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <span className="eyebrow">EVALUATION RUBRIC</span>
                  <ul style={{ marginTop: "0.4rem", paddingLeft: "1.1rem" }}>
                    {project.rubric.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </div>
              </div>

              <div
                style={{
                  marginTop: "1rem",
                  paddingTop: "0.9rem",
                  borderTop: "1px solid rgba(255,255,255,0.08)",
                  display: "grid",
                  gap: "0.65rem",
                }}
              >
                <span className="eyebrow">
                  SUBMIT PORTFOLIO EVIDENCE ({project.evidence_category.toUpperCase()})
                </span>
                <div
                  style={{
                    display: "grid",
                    gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
                    gap: "0.65rem",
                  }}
                >
                  <input
                    className="input"
                    aria-label={`Artifact summary for ${project.title}`}
                    placeholder="What you built, benchmarked, or deployed…"
                    value={evidenceText[project.project_id] ?? ""}
                    onChange={(e) =>
                      setEvidenceText((prev) => ({
                        ...prev,
                        [project.project_id]: e.target.value,
                      }))
                    }
                  />
                  <input
                    className="input"
                    aria-label={`Repository or demo URL for ${project.title}`}
                    placeholder="https://github.com/... (optional proof link)"
                    value={evidenceUrl[project.project_id] ?? ""}
                    onChange={(e) =>
                      setEvidenceUrl((prev) => ({
                        ...prev,
                        [project.project_id]: e.target.value,
                      }))
                    }
                  />
                </div>

                <div
                  style={{
                    display: "flex",
                    gap: "0.6rem",
                    flexWrap: "wrap",
                    alignItems: "center",
                  }}
                >
                  <button
                    type="button"
                    className="btn btn-ghost"
                    disabled={busyId === project.project_id || apiMode === "mock"}
                    onClick={() => void handleSave(project.project_id, "saved")}
                  >
                    <Clock size={14} />{" "}
                    {project.progress_status === "saved" ? "Saved" : "Save"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    disabled={busyId === project.project_id || apiMode === "mock"}
                    onClick={() =>
                      void handleSubmitEvidence(project.project_id, "in_progress")
                    }
                  >
                    <Play size={14} /> Mark in progress
                  </button>
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={busyId === project.project_id || apiMode === "mock"}
                    onClick={() =>
                      void handleSubmitEvidence(project.project_id, "completed")
                    }
                  >
                    <Check size={14} />{" "}
                    {busyId === project.project_id
                      ? "Saving…"
                      : "Save completion & evidence"}
                  </button>
                  {project.evidence_url && (
                    <a
                      href={project.evidence_url}
                      target="_blank"
                      rel="noreferrer"
                      className="btn btn-ghost"
                    >
                      <ExternalLink size={14} /> Open artifact
                    </a>
                  )}
                </div>
              </div>
            </GlassEffect>
          ))}
        </div>
      )}
    </>
  );
}

export function PassportScreen() {
  const [passport, setPassport] = useState<PassportPayload | null>(null);
  const [selectedSections, setSelectedSections] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusMessage, setStatusMessage] = useState("");
  const [downloading, setDownloading] = useState(false);

  const loadPassport = useCallback(async (sections?: string[]) => {
    setLoading(true);
    setError("");
    try {
      const qs =
        sections && sections.length > 0
          ? `?sections=${encodeURIComponent(sections.join(","))}`
          : "";
      const payload = await apiRequest<PassportPayload>(`/passport${qs}`);
      setPassport(payload);
      setSelectedSections(
        payload.included_sections?.length
          ? payload.included_sections
          : payload.available_sections ?? [],
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load skill passport.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadPassport();
  }, [loadPassport]);

  const toggleSection = (sec: string) => {
    setSelectedSections((prev) =>
      prev.includes(sec) ? prev.filter((item) => item !== sec) : [...prev, sec],
    );
  };

  const applySelection = () => {
    if (!selectedSections.length) {
      setError("Select at least one passport section to export.");
      return;
    }
    void loadPassport(selectedSections);
  };

  const copyJson = async () => {
    setError("");
    setStatusMessage("");
    try {
      const exported = await apiRequest<PassportPayload>("/passport/export", {
        method: "POST",
        body: JSON.stringify({
          sections: selectedSections.length ? selectedSections : undefined,
          format: "json",
        }),
      });
      await navigator.clipboard.writeText(JSON.stringify(exported, null, 2));
      setStatusMessage("Copied portable Skill Passport JSON to clipboard.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not export JSON passport.",
      );
    }
  };

  const downloadPdf = async () => {
    setDownloading(true);
    setError("");
    setStatusMessage("");
    try {
      const qs = selectedSections.length
        ? `?sections=${encodeURIComponent(selectedSections.join(","))}`
        : "";
      const blob = await apiDownload(`/passport/pdf${qs}`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "skillora_skill_passport.pdf";
      a.click();
      URL.revokeObjectURL(url);
      setStatusMessage("Downloaded portable Skill Passport PDF.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not download passport PDF.",
      );
    } finally {
      setDownloading(false);
    }
  };

  const available = passport?.available_sections ?? Object.keys(PASSPORT_SECTION_LABELS);

  return (
    <>
      <PhaseHeader
        eyebrow="PORTABLE SKILL PASSPORT"
        title="Share structured evidence without raw resumes."
        description={
          passport?.disclaimer ??
          "Candidate-controlled evidence bundle distinguishing resume cues, self-confirmed skills, practice assessments, and project evidence."
        }
        action={
          <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
            <button type="button" className="btn btn-ghost" onClick={() => void copyJson()}>
              <Copy size={14} /> Copy JSON
            </button>
            <button
              type="button"
              className="btn btn-primary"
              disabled={downloading}
              onClick={() => void downloadPdf()}
            >
              <Download size={14} />{" "}
              {downloading ? "Exporting PDF…" : "Download PDF"}
            </button>
          </div>
        }
      />

      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}
      {statusMessage && (
        <p className="inline-status" role="status">
          {statusMessage}
        </p>
      )}

      {loading ? (
        <GlassEffect className="live-resource-state" role="status">
          <span className="eyebrow">LOADING PASSPORT</span>
          <p>Assembling candidate-owned evidence sections…</p>
        </GlassEffect>
      ) : (
        <>
          <div className="screen-metrics">
            <Metric
              label="RAW RESUME PRIVACY"
              value={passport?.raw_resume_excluded ? "EXCLUDED" : "INCLUDED"}
              detail="Raw resume text is stripped from exports"
              accent="teal"
            />
            <Metric
              label="CONFIRMED SKILLS"
              value={passport?.evidence_counts?.user_confirmed_skills ?? 0}
              detail={`${passport?.evidence_counts?.resume_extracted_skills ?? 0} resume-extracted`}
              accent="blue"
            />
            <Metric
              label="PRACTICE ASSESSMENTS"
              value={passport?.evidence_counts?.assessment_attempts ?? 0}
              detail="Self-check practice attempts"
              accent="purple"
            />
            <Metric
              label="PORTFOLIO ARTIFACTS"
              value={passport?.evidence_counts?.projects_tracked ?? 0}
              detail={`${passport?.evidence_counts?.completed_milestones ?? 0} completed roadmap milestones`}
              accent="amber"
            />
          </div>

          <GlassEffect style={{ padding: "1.25rem", marginBottom: "1rem" }}>
            <div className="panel-heading">
              <div>
                <span className="eyebrow">CANDIDATE DISCLOSURE CONTROLS</span>
                <h2>Choose sections included in your export</h2>
              </div>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={applySelection}
              >
                <ShieldCheck size={14} /> Refresh preview
              </button>
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
              {available.map((sec) => {
                const active = selectedSections.includes(sec);
                return (
                  <button
                    key={sec}
                    type="button"
                    className={`chip ${active ? "active" : ""}`}
                    onClick={() => toggleSection(sec)}
                  >
                    {PASSPORT_SECTION_LABELS[sec] ?? sec}
                  </button>
                );
              })}
            </div>
          </GlassEffect>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))",
              gap: "1rem",
            }}
          >
            {passport?.identity && (
              <GlassEffect style={{ padding: "1.25rem" }}>
                <span className="eyebrow">
                  <BadgeCheck size={12} /> IDENTITY
                </span>
                <h3 style={{ margin: "0.35rem 0" }}>
                  {passport.identity.display_name || "Candidate"}
                </h3>
                <p style={{ opacity: 0.85 }}>
                  {passport.identity.headline || "No headline set"}
                </p>
                <p className="text-secondary opacity-80">
                  Experience:{" "}
                  {passport.identity.experience_years ?? "Not specified"} yrs (
                  {passport.identity.experience_years_source || "unknown"})
                </p>
                {passport.target_roles?.target_role && (
                  <p className="text-secondary opacity-85">
                    Target role: {passport.target_roles.target_role}
                  </p>
                )}
              </GlassEffect>
            )}

            <GlassEffect style={{ padding: "1.25rem" }}>
              <span className="eyebrow">USER-CONFIRMED SKILLS</span>
              <h3 style={{ margin: "0.35rem 0" }}>Self-confirmed proficiency</h3>
              {passport?.confirmed_skills?.length ? (
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem" }}>
                  {passport.confirmed_skills.map((s) => (
                    <span className="chip" key={s.skill_name}>
                      {s.skill_name} ({s.proficiency ?? "—"}%)
                    </span>
                  ))}
                </div>
              ) : (
                <p style={{ opacity: 0.75 }}>
                  No user-confirmed skills selected or saved yet.
                </p>
              )}
            </GlassEffect>

            <GlassEffect style={{ padding: "1.25rem" }}>
              <span className="eyebrow">PRACTICE ASSESSMENTS</span>
              <h3 style={{ margin: "0.35rem 0" }}>Non-certified checks</h3>
              {passport?.assessment_evidence?.length ? (
                <ul style={{ paddingLeft: "1.1rem" }}>
                  {passport.assessment_evidence.map((a, idx) => (
                    <li key={`${a.skill_name}-${idx}`}>
                      <strong>{a.skill_name}</strong>: {a.score_pct ?? "—"}% (
                      {a.content_origin || "curated_practice"})
                    </li>
                  ))}
                </ul>
              ) : (
                <p style={{ opacity: 0.75 }}>No practice attempts saved yet.</p>
              )}
            </GlassEffect>

            <GlassEffect style={{ padding: "1.25rem" }}>
              <span className="eyebrow">PORTFOLIO PROJECT EVIDENCE</span>
              <h3 style={{ margin: "0.35rem 0" }}>Tracked artifacts</h3>
              {passport?.project_evidence?.length ? (
                <ul style={{ paddingLeft: "1.1rem" }}>
                  {passport.project_evidence.map((p) => (
                    <li key={p.project_id}>
                      <strong>{p.title}</strong> ({p.status})
                      {p.evidence_text ? ` — ${p.evidence_text}` : ""}
                    </li>
                  ))}
                </ul>
              ) : (
                <p style={{ opacity: 0.75 }}>
                  No project evidence attached yet.
                </p>
              )}
            </GlassEffect>
          </div>
          <Phase6PassportExtensions
            passport={passport as unknown as Record<string, unknown>}
            selectedSections={selectedSections}
          />
          <CandidateSharingPanel />
        </>
      )}
    </>
  );
}

export type ConfirmedSkillRecord = {
  canonical_skill_id?: string | null;
  skill_name: string;
  proficiency?: number | null;
  source?: string;
  notes?: string | null;
};

export type CandidateProfilePayload = {
  id: string;
  display_name?: string | null;
  headline?: string | null;
  career_summary?: string | null;
  target_role?: string | null;
  preferred_locations?: string[];
  preferred_employment_type?: string | null;
  experience_years?: number | null;
  experience_years_source?: string | null;
  selected_resume_id?: string | null;
  user_confirmed_skills?: ConfirmedSkillRecord[];
  resume_extracted_skills?: ConfirmedSkillRecord[];
  available_resumes?: Array<{
    id: string;
    filename: string;
    skills_count?: number;
    skill_count?: number;
  }>;
  completion_pct?: number;
  history_count?: number;
};

type ProfileHistoryItem = {
  timestamp?: string;
  changed_fields?: string[];
  change_note?: string | null;
  action?: string;
  created_at?: string;
  summary?: string;
};

export function CandidateProfilePanel({
  onResumeSelected,
  onConfirmedSkillsChanged,
}: {
  onResumeSelected?: (resumeId: string) => void;
  onConfirmedSkillsChanged?: (skills: ConfirmedSkillRecord[]) => void;
}) {
  const queryClient = useQueryClient();
  const [profile, setProfile] = useState<CandidateProfilePayload | null>(null);
  const [displayName, setDisplayName] = useState("");
  const [headline, setHeadline] = useState("");
  const [targetRole, setTargetRole] = useState("");
  const [locationsText, setLocationsText] = useState("");
  const [expYears, setExpYears] = useState("");
  const [selectedResumeId, setSelectedResumeId] = useState("");
  const [confirmedSkills, setConfirmedSkills] = useState<ConfirmedSkillRecord[]>([]);
  const [newSkillName, setNewSkillName] = useState("");
  const [newSkillLevel, setNewSkillLevel] = useState(0.7);
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyItems, setHistoryItems] = useState<ProfileHistoryItem[]>([]);
  const [availableRoles, setAvailableRoles] = useState<Array<{ title: string; category?: string }>>([]);
  const [analyzingRole, setAnalyzingRole] = useState(false);

  useEffect(() => {
    let active = true;
    apiRequest<{ roles: Array<{ title: string; category?: string }> }>("/jobs/roles")
      .then((data) => {
        if (active && data?.roles) setAvailableRoles(data.roles);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const onConfirmedRef = useRef(onConfirmedSkillsChanged);
  useEffect(() => {
    onConfirmedRef.current = onConfirmedSkillsChanged;
  }, [onConfirmedSkillsChanged]);

  const hydrate = useCallback((p: CandidateProfilePayload) => {
    setProfile(p);
    setDisplayName(p.display_name ?? "");
    setHeadline(p.headline ?? "");
    setTargetRole(p.target_role ?? "");
    setLocationsText((p.preferred_locations ?? []).join(", "));
    setExpYears(
      p.experience_years !== null && p.experience_years !== undefined
        ? String(p.experience_years)
        : "",
    );
    setSelectedResumeId(p.selected_resume_id ?? "");
    const skillsList = p.user_confirmed_skills ?? [];
    setConfirmedSkills(skillsList);
    onConfirmedRef.current?.(skillsList);
  }, []);

  useEffect(() => {
    let active = true;
    apiRequest<CandidateProfilePayload>("/profile")
      .then((data) => {
        if (active) hydrate(data);
      })
      .catch((err) => {
        if (active)
          setErrorMsg(
            err instanceof Error ? err.message : "Could not load candidate profile.",
          );
      });
    return () => {
      active = false;
    };
  }, [hydrate]);

  const saveProfile = async (
    nextSkills?: ConfirmedSkillRecord[],
    nextResumeId?: string,
  ) => {
    setSaving(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      const skillsToSave = (nextSkills ?? confirmedSkills).map((s) => ({
        canonical_skill_id: s.canonical_skill_id ?? null,
        skill_name: s.skill_name,
        proficiency:
          typeof s.proficiency === "number"
            ? Math.max(0, Math.min(1, s.proficiency))
            : 0.7,
        source: "user_confirmed",
      }));
      const payload = await apiRequest<CandidateProfilePayload>("/profile", {
        method: "PATCH",
        body: JSON.stringify({
          display_name: displayName.trim() || null,
          headline: headline.trim() || null,
          target_role: targetRole.trim() || null,
          preferred_locations: locationsText
            .split(",")
            .map((v) => v.trim())
            .filter(Boolean),
          experience_years:
            expYears.trim() !== "" && !Number.isNaN(Number(expYears))
              ? Number(expYears)
              : null,
          selected_resume_id:
            (nextResumeId ?? selectedResumeId) || null,
          user_confirmed_skills: skillsToSave,
        }),
      });
      hydrate(payload);
      if (payload.selected_resume_id) {
        if (typeof window !== "undefined") {
          window.sessionStorage.setItem(
            "skillora-active-resume",
            payload.selected_resume_id,
          );
        }
        onResumeSelected?.(payload.selected_resume_id);
      }
      onConfirmedSkillsChanged?.(payload.user_confirmed_skills ?? nextSkills ?? confirmedSkills);
      await queryClient.invalidateQueries({ queryKey: ["skillora"] });
      setStatusMsg("Persistent candidate profile saved.");
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Failed to save candidate profile.",
      );
    } finally {
      setSaving(false);
    }
  };

  const runTargetRoleAnalysis = async () => {
    if (!targetRole.trim()) return;
    setAnalyzingRole(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      await saveProfile();
      await apiRequest("/analyses/run", {
        method: "POST",
        body: JSON.stringify({ target_role: targetRole.trim() }),
      });
      await queryClient.invalidateQueries({ queryKey: ["skillora"] });
      setStatusMsg(`Analyzed target role "${targetRole.trim()}". Calculations, dashboard & What-If simulator synchronized.`);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Role analysis failed.");
    } finally {
      setAnalyzingRole(false);
    }
  };

  const addConfirmedSkill = () => {
    const clean = newSkillName.trim();
    if (!clean) return;
    if (
      confirmedSkills.some(
        (s) => s.skill_name.toLowerCase() === clean.toLowerCase(),
      )
    ) {
      setErrorMsg(`"${clean}" is already in user-confirmed skills.`);
      return;
    }
    const updated = [
      ...confirmedSkills,
      { skill_name: clean, proficiency: newSkillLevel, source: "user_confirmed" },
    ];
    setConfirmedSkills(updated);
    setNewSkillName("");
    void saveProfile(updated);
  };

  const removeConfirmedSkill = (skillName: string) => {
    const updated = confirmedSkills.filter(
      (s) => s.skill_name.toLowerCase() !== skillName.toLowerCase(),
    );
    setConfirmedSkills(updated);
    void saveProfile(updated);
  };

  const loadHistory = async () => {
    if (historyOpen) {
      setHistoryOpen(false);
      return;
    }
    try {
      const res = await apiRequest<
        { history?: ProfileHistoryItem[] } | ProfileHistoryItem[]
      >("/profile/history");
      setHistoryItems(Array.isArray(res) ? res : res.history ?? []);
      setHistoryOpen(true);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Unable to load profile history.",
      );
    }
  };

  return (
    <GlassEffect style={{ padding: "1.25rem", marginBottom: "1rem" }}>
      <div className="panel-heading">
        <div>
          <span className="eyebrow">
            PERSISTENT CANDIDATE PROFILE · COMPLETION{" "}
            {profile?.completion_pct ?? 0}%
          </span>
          <h2>Identity, target role & source-tagged skills</h2>
        </div>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => void loadHistory()}
          >
            {historyOpen ? "Hide history" : "Profile history"}
          </button>
          <button
            type="button"
            className="btn btn-primary"
            disabled={saving || apiMode === "mock"}
            onClick={() => void saveProfile()}
          >
            <Check size={14} /> {saving ? "Saving…" : "Save career profile"}
          </button>
        </div>
      </div>

      {errorMsg && (
        <p className="inline-error" role="alert">
          {errorMsg}
        </p>
      )}
      {statusMsg && (
        <p className="inline-status" role="status">
          {statusMsg}
        </p>
      )}

      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(210px, 1fr))",
          gap: "0.75rem",
          marginTop: "0.75rem",
        }}
      >
        <label style={{ display: "grid", gap: "0.3rem" }}>
          <span className="eyebrow">DISPLAY NAME</span>
          <input
            className="input"
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
            placeholder="Your name"
          />
        </label>
        <label style={{ display: "grid", gap: "0.3rem" }}>
          <span className="eyebrow">HEADLINE</span>
          <input
            className="input"
            value={headline}
            onChange={(e) => setHeadline(e.target.value)}
            placeholder="e.g. Backend & Data Engineer"
          />
        </label>
        <label style={{ display: "grid", gap: "0.3rem" }}>
          <span className="eyebrow">TARGET ROLE</span>
          <div style={{ display: "flex", gap: "0.35rem" }}>
            <input
              className="input"
              list="profile-target-roles-list"
              value={targetRole}
              onChange={(e) => setTargetRole(e.target.value)}
              placeholder="e.g. Senior ML Engineer"
              style={{ flex: 1 }}
            />
            <button
              type="button"
              className="btn btn-ghost"
              disabled={analyzingRole || !targetRole.trim()}
              title="Run 5-D analysis for this target role"
              onClick={() => void runTargetRoleAnalysis()}
            >
              <Sparkles size={14} />
              {analyzingRole ? "Analyzing…" : "Analyze"}
            </button>
          </div>
          <datalist id="profile-target-roles-list">
            {availableRoles.map((r) => (
              <option key={r.title} value={r.title}>
                {r.category ? `${r.title} (${r.category})` : r.title}
              </option>
            ))}
          </datalist>
        </label>
        <label style={{ display: "grid", gap: "0.3rem" }}>
          <span className="eyebrow">EXPERIENCE (YEARS)</span>
          <input
            className="input"
            type="number"
            min="0"
            max="60"
            step="0.5"
            value={expYears}
            onChange={(e) => setExpYears(e.target.value)}
            placeholder="e.g. 3.5"
          />
        </label>
        <label style={{ display: "grid", gap: "0.3rem" }}>
          <span className="eyebrow">PREFERRED LOCATIONS</span>
          <input
            className="input"
            value={locationsText}
            onChange={(e) => setLocationsText(e.target.value)}
            placeholder="Remote, Bengaluru, London"
          />
        </label>
        {(profile?.available_resumes?.length ?? 0) > 0 && (
          <label style={{ display: "grid", gap: "0.3rem" }}>
            <span className="eyebrow">ACTIVE RESUME RECORD</span>
            <select
              className="input"
              value={selectedResumeId}
              onChange={(e) => {
                setSelectedResumeId(e.target.value);
                if (apiMode === "live") {
                  void saveProfile(undefined, e.target.value);
                }
              }}
            >
              {profile?.available_resumes?.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.filename} ({r.skills_count ?? r.skill_count ?? 0} skills)
                </option>
              ))}
            </select>
          </label>
        )}
      </div>

      <div
        style={{
          marginTop: "1rem",
          paddingTop: "0.9rem",
          borderTop: "1px solid rgba(255,255,255,0.08)",
        }}
      >
        <span className="eyebrow">
          USER-CONFIRMED SKILLS (SOURCE: USER_CONFIRMED · SEPARATE FROM RESUME)
        </span>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: "0.45rem",
            marginTop: "0.5rem",
          }}
        >
          {confirmedSkills.length ? (
            confirmedSkills.map((s) => (
              <span key={s.skill_name} className="chip active">
                {s.skill_name} ·{" "}
                {typeof s.proficiency === "number"
                  ? `${Math.round(s.proficiency <= 1 ? s.proficiency * 100 : s.proficiency * 20)}%`
                  : "Confirmed"}
                {apiMode === "live" && (
                  <button
                    type="button"
                    aria-label={`Remove ${s.skill_name}`}
                    style={{
                      marginLeft: "0.35rem",
                      background: "transparent",
                      border: "none",
                      color: "inherit",
                      cursor: "pointer",
                    }}
                    onClick={() => removeConfirmedSkill(s.skill_name)}
                  >
                    ×
                  </button>
                )}
              </span>
            ))
          ) : (
            <span className="text-secondary opacity-75">
              No user-confirmed skills added yet.
            </span>
          )}
        </div>

        <div
          style={{
            display: "flex",
            gap: "0.55rem",
            flexWrap: "wrap",
            marginTop: "0.65rem",
            alignItems: "center",
          }}
        >
          <input
            className="input"
            style={{ maxWidth: "240px" }}
            placeholder="Add confirmed skill (e.g. FastAPI)"
            value={newSkillName}
            onChange={(e) => setNewSkillName(e.target.value)}
          />
          <select
            className="input"
            style={{ maxWidth: "170px" }}
            value={String(newSkillLevel)}
            onChange={(e) => setNewSkillLevel(Number(e.target.value))}
          >
            <option value="0.4">Working (40%)</option>
            <option value="0.7">Proficient (70%)</option>
            <option value="0.9">Advanced (90%)</option>
          </select>
          <button
            type="button"
            className="btn btn-ghost"
            disabled={apiMode === "mock" || !newSkillName.trim()}
            onClick={addConfirmedSkill}
          >
            Add confirmed skill
          </button>
        </div>
      </div>

      {historyOpen && (
        <div
          style={{
            marginTop: "0.9rem",
            paddingTop: "0.75rem",
            borderTop: "1px solid rgba(255,255,255,0.08)",
          }}
        >
          <span className="eyebrow">RECENT PROFILE HISTORY</span>
          {historyItems.length ? (
            <ul style={{ paddingLeft: "1.1rem", marginTop: "0.4rem" }}>
              {historyItems.slice(0, 8).map((item, idx) => (
                <li key={idx} className="text-secondary opacity-85">
                  <strong>{item.timestamp ?? item.created_at ?? "Update"}</strong>:{" "}
                  {item.summary ??
                    (item.changed_fields?.length
                      ? `Updated ${item.changed_fields.join(", ")}`
                      : item.action ?? "Profile updated")}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-secondary opacity-75">
              No profile changes logged yet.
            </p>
          )}
        </div>
      )}
    </GlassEffect>
  );
}

