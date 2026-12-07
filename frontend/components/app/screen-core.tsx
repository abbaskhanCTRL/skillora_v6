"use client";

import { Fragment, useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  ChevronDown,
  FileText,
  Filter,
  MapPin,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Ring,
  RingChart,
  RingCenter,
  RingLegend,
} from "@/components/charts/ring-chart";
import { GlassEffect } from "@/components/ui/glass-effect";
import {
  jobs,
  marketSeries,
  overallReadiness,
  readiness,
  skills,
} from "@/lib/mock-data";
import type { Job, ReadinessDimension, Skill } from "@/lib/mock-data";
import { useQueryClient } from "@tanstack/react-query";
import { apiMode, apiRequest } from "@/lib/api";
import { useSkilloraResource } from "@/lib/hooks";
import {
  CandidateProfilePanel,
  type CandidateProfilePayload,
  type ConfirmedSkillRecord,
} from "@/components/app/screen-phase3";
import {
  FeedbackWidget,
  Header,
  Metric,
  MiniScore,
} from "@/components/app/screen-shared";

type Props = { route: string };

function Label({ children }: { children: React.ReactNode }) {
  return <span className="sample-label">{children}</span>;
}
function EmptyState({
  title,
  detail,
  action,
}: {
  title: string;
  detail: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="empty-state">
      <span className="empty-state-icon">
        <Search size={20} />
      </span>
      <strong>{title}</strong>
      <p>{detail}</p>
      {action}
    </div>
  );
}

type DashboardData = {
  overall_readiness?: number;
  overall?: number;
  dimensions: Array<
    Partial<ReadinessDimension> & { label: string; value: number }
  >;
  top_gaps?: Skill[];
  best_fit_roles?: Job[];
  jobs?: Job[];
  skill_count?: number;
  roadmap_progress?: { completed: number; total: number };
};
const sampleDashboard: DashboardData = {
  overall_readiness: overallReadiness,
  dimensions: readiness,
  top_gaps: skills.filter((skill) => skill.level < skill.required),
  best_fit_roles: jobs,
  skill_count: skills.length,
  roadmap_progress: { completed: 2, total: 9 },
};

function Dashboard() {
  const [showReminder, setShowReminder] = useState(true);
  const [hovered, setHovered] = useState<number | null>(null);
  const {
    data: overview,
    isLoading,
    error,
  } = useSkilloraResource<DashboardData>(
    "dashboard",
    "/dashboard",
    sampleDashboard,
  );
  const { data: jobRows } = useSkilloraResource<Job[]>("jobs", "/jobs", jobs);
  const { data: gapRows } = useSkilloraResource<Skill[]>(
    "gaps",
    "/gaps",
    skills,
  );
  const { data: marketRows } = useSkilloraResource<
    typeof marketSeries | { series?: typeof marketSeries }
  >("market", "/market", marketSeries);
  const marketChartData = Array.isArray(marketRows)
    ? marketRows
    : (marketRows?.series ?? (apiMode === "mock" ? marketSeries : []));
  if (apiMode === "live" && !overview)
    return (
      <>
        <Header
          title="A clearer read on your next move."
          eyebrow="PERSONAL OVERVIEW"
          description="Your readiness and evidence data come from the configured API."
        />
        <GlassEffect
          className="live-resource-state"
          role={error ? "alert" : "status"}
        >
          <span className="eyebrow">
            {error ? "LIVE API UNAVAILABLE" : "LOADING DASHBOARD"}
          </span>
          <p>
            {error instanceof Error
              ? error.message
              : isLoading
                ? "Fetching readiness dimensions, current roles and top skill gaps…"
                : "No dashboard response was returned."}
          </p>
          <button
            type="button"
            className="btn btn-ghost"
            onClick={() => window.location.reload()}
          >
            Retry request <ArrowRight size={14} />
          </button>
        </GlassEffect>
      </>
    );
  const source = overview ?? sampleDashboard;
  const score =
    source.overall_readiness ??
    source.overall ??
    (apiMode === "mock" ? overallReadiness : undefined);
  const chartData = source.dimensions.map((item, index) => ({
    label: item.label,
    short: item.short ?? readiness[index]?.short ?? item.label,
    value: item.value,
    weight: item.weight ?? readiness[index]?.weight ?? 0,
    color: item.color ?? readiness[index]?.color ?? "#2E5BFF",
    maxValue: 100,
  }));
  const availableJobs =
    source.best_fit_roles ??
    source.jobs ??
    jobRows ??
    (apiMode === "mock" ? jobs : []);
  const featured = availableJobs[0];
  const job: Job | undefined = featured
    ? apiMode === "mock"
      ? { ...jobs[0]!, ...featured, skills: featured.skills ?? jobs[0]!.skills }
      : {
          id: featured.id,
          title: featured.title,
          company: featured.company || "Company not supplied",
          location: featured.location || "Location not supplied",
          remote: featured.remote ?? false,
          source: featured.source,
          match: featured.match ?? 0,
          salary: featured.salary || "Not supplied",
          trend: featured.trend || "No demand signal returned",
          skills: featured.skills ?? [],
        }
    : undefined;
  const gapSource =
    source.top_gaps ?? gapRows ?? (apiMode === "mock" ? skills : []);
  const topGaps = gapSource
    .filter((skill) => skill.level < skill.required)
    .slice(0, 4);
  return (
    <>
      <Header
        title="A clearer read on your next move."
        eyebrow="PERSONAL OVERVIEW"
        description="Your current role fit, evidence gaps and next best actions—together in one place."
        action={
          <Link className="btn btn-primary" href="/resume">
            <Upload size={15} /> Upload resume
          </Link>
        }
      />
      <div className="screen-metrics">
        <Metric
          label="OVERALL READINESS"
          value={score ?? "—"}
          suffix={score === undefined ? "" : "%"}
          detail={
            apiMode === "mock"
              ? "+4 this month · sample"
              : "Returned by the configured API"
          }
          accent="teal"
        />
        <Metric
          label="ROLES IN VIEW"
          value={jobRows?.length ?? availableJobs.length}
          detail={
            apiMode === "mock" ? "Sample role feed" : "Configured API results"
          }
          accent="blue"
        />
        <Metric
          label="SKILL EVIDENCE"
          value={
            source.skill_count ?? (apiMode === "mock" ? skills.length : "—")
          }
          detail={`${topGaps.length} gaps returned`}
          accent="purple"
        />
        <Metric
          label="ROADMAP PROGRESS"
          value={
            source.roadmap_progress
              ? `${source.roadmap_progress.completed} / ${source.roadmap_progress.total}`
              : apiMode === "mock"
                ? "2 / 9"
                : "—"
          }
          detail={
            apiMode === "mock"
              ? "Illustrative plan checkpoints"
              : "API-returned progress"
          }
          accent="amber"
        />
      </div>
      <div className="dashboard-grid">
        <GlassEffect className="dashboard-readiness">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">ROLE READINESS · 5 DIMENSIONS</span>
              <h2>Show the “why”</h2>
            </div>
            <Link href="/simulator" className="icon-link">
              SIMULATE <ArrowUpRight size={13} />
            </Link>
          </div>
          <div className="dashboard-ring-row">
            <div className="dashboard-ring">
              {score === undefined ? (
                <div className="readiness-unavailable" role="status">
                  —<small>API score not returned</small>
                </div>
              ) : (
                <RingChart
                  data={chartData}
                  size={238}
                  strokeWidth={10}
                  ringGap={6}
                  baseInnerRadius={39}
                  defaultValue={score}
                  hoveredIndex={hovered}
                  onHoverChange={setHovered}
                >
                  {chartData.map((item, index) => (
                    <Ring key={item.label} index={index} />
                  ))}
                  <RingCenter />
                </RingChart>
              )}
            </div>
            <div className="dimension-list">
              {chartData.map((dimension, index) => (
                <button
                  type="button"
                  className={`dimension-item ${hovered === index ? "active" : ""}`}
                  key={dimension.label}
                  onMouseEnter={() => setHovered(index)}
                  onFocus={() => setHovered(index)}
                  onMouseLeave={() => setHovered(null)}
                  onBlur={() => setHovered(null)}
                >
                  <i style={{ background: dimension.color }} />
                  <span>
                    {dimension.label}
                    <small>{dimension.weight}% weight</small>
                  </span>
                  <strong>{dimension.value}</strong>
                </button>
              ))}
            </div>
          </div>
          <p className="panel-caption">
            A compatibility indicator—not a hiring probability.{" "}
            {apiMode === "mock" && <Label>Sample data</Label>}
          </p>
        </GlassEffect>
        {job ? (
          <GlassEffect className="dashboard-next">
            <div className="panel-heading">
              <div>
                <span className="eyebrow">
                  BEST-FIT {apiMode === "mock" ? "SAMPLE " : ""}ROLE
                </span>
                <h2>{job.title}</h2>
              </div>
              <MiniScore value={job.match} label="Role fit" />
            </div>
            <p className="dashboard-company">
              {job.company} · {job.location}
            </p>
            <div className="match-bar">
              <i style={{ width: `${job.match}%` }} />
            </div>
            <div className="dashboard-role-facts">
              <span>
                <strong>{job.salary}</strong>
                <small>
                  {apiMode === "mock" ? "sample salary band" : "salary band"}
                </small>
              </span>
              <span>
                <strong>{job.trend}</strong>
                <small>
                  {apiMode === "mock" ? "illustrative signal" : "market signal"}
                </small>
              </span>
            </div>
            <p className="dashboard-reason">
              <b>WHY IT FITS</b>{" "}
              {apiMode === "mock"
                ? `Your ${job.skills[0] ?? "skill"} evidence aligns with this sample of role requirements.`
                : "Review the API-returned role, skills and evidence before relying on this compatibility score."}
            </p>
            <Link href={`/jobs/${job.id}`} className="text-link">
              Inspect role fit <ArrowRight size={14} />
            </Link>
          </GlassEffect>
        ) : (
          <GlassEffect className="dashboard-next">
            <span className="eyebrow">BEST-FIT ROLE</span>
            <h2>No role was returned.</h2>
            <p>
              The connected service did not provide a recommendation. Try the
              job feed or reconnect the backend.
            </p>
            <Link className="text-link" href="/jobs">
              Open live jobs <ArrowRight size={14} />
            </Link>
          </GlassEffect>
        )}
      </div>
      <div className="dashboard-lower">
        <GlassEffect className="panel-card">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">TOP SKILL GAPS</span>
              <h2>High-impact next steps</h2>
            </div>
            <Link className="icon-link" href="/gaps">
              VIEW ALL <ArrowUpRight size={13} />
            </Link>
          </div>
          {topGaps.map((skill) => (
            <div className="dashboard-gap-row" key={skill.name}>
              <span className="gap-priority">
                {skill.criticality === "Critical" ? "!" : "·"}
              </span>
              <strong>{skill.name}</strong>
              <div className="mini-track">
                <i style={{ width: `${skill.level}%` }} />
                <b style={{ left: `${skill.required}%` }} />
              </div>
              <span>{skill.required - skill.level} pts</span>
            </div>
          ))}
          <Link className="subtle-link" href="/roadmap">
            Open learning plan <ArrowRight size={14} />
          </Link>
        </GlassEffect>
        <GlassEffect className="panel-card market-pulse">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">MARKET PULSE</span>
              <h2>Skill demand trend</h2>
            </div>
            {apiMode === "mock" && <Label>SAMPLE</Label>}
          </div>
          <div className="market-mini-chart">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart
                data={marketChartData}
              >
                <defs>
                  <linearGradient id="pulse-fill" x1="0" x2="0" y1="0" y2="1">
                    <stop offset="0%" stopColor="#00DFC1" stopOpacity={0.28} />
                    <stop offset="100%" stopColor="#00DFC1" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="quarter" hide />
                <YAxis hide domain={[35, 90]} />
                <Tooltip
                  contentStyle={{
                    background: "#111114",
                    border: "1px solid rgba(255,255,255,.12)",
                    borderRadius: 8,
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="demand"
                  stroke="#2E5BFF"
                  fill="url(#pulse-fill)"
                  strokeWidth={2}
                  connectNulls={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
          <p className="panel-caption">
            {apiMode === "mock"
              ? "Python sample index · illustrative historical/forecast series."
              : marketChartData.length
                ? "Market series returned by the configured API."
                : "No market series returned by the API."}
          </p>
        </GlassEffect>
        {showReminder && (
          <GlassEffect className="reminder-card">
            <button
              className="dismiss"
              type="button"
              aria-label="Dismiss reminder"
              onClick={() => setShowReminder(false)}
            >
              <X size={15} />
            </button>
            <span className="eyebrow">
              <i />
              NEXT CHECK-IN
            </span>
            <h2>Log what happened next.</h2>
            <p>
              Update an application milestone to keep your progress view
              current.
            </p>
            <Link className="text-link" href="/outcomes">
              Add an outcome <ArrowRight size={14} />
            </Link>
          </GlassEffect>
        )}
      </div>
    </>
  );
}
type ResumeUploadResult = {
  id?: string;
  resume_id?: string;
  filename?: string;
  status?: string;
  skills?: Array<{
    name?: string;
    skill?: string;
    evidence?: string;
    section?: string;
  }>;
};

function ResumeScreen() {
  const router = useRouter();
  const [files, setFiles] = useState<File[]>([]);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState("");
  const [drag, setDrag] = useState(false);
  const [previewUrl, setPreviewUrl] = useState("");
  const [previewText, setPreviewText] = useState("");
  const [results, setResults] = useState<ResumeUploadResult[]>([]);
  const [busy, setBusy] = useState(false);
  const [targetRole, setTargetRole] = useState("");
  const [availableRoles, setAvailableRoles] = useState<Array<{ title: string; category?: string }>>([]);
  const [analyzingRole, setAnalyzingRole] = useState(false);
  const [analysisSuccess, setAnalysisSuccess] = useState("");
  const [activeResumeId, setActiveResumeId] = useState("");
  const done = progress === 100;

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

  const handleRunTargetAnalysis = async (selectedRole: string) => {
    const roleToUse = selectedRole.trim() || targetRole.trim();
    if (!roleToUse) return;
    setAnalyzingRole(true);
    setError("");
    setAnalysisSuccess("");
    try {
      if (apiMode === "live") {
        await apiRequest("/profile", {
          method: "PATCH",
          body: JSON.stringify({ target_role: roleToUse }),
        }).catch(() => {});

        const rid = activeResumeId || window.sessionStorage.getItem("skillora-active-resume") || "";
        await apiRequest("/analyses/run", {
          method: "POST",
          body: JSON.stringify({
            resume_id: rid || undefined,
            target_role: roleToUse,
          }),
        });
        setAnalysisSuccess(`Compatibility analysis completed for target role: ${roleToUse}`);
        setTimeout(() => {
          router.push("/analyzer");
        }, 800);
      } else {
        setAnalysisSuccess(`Target role benchmark set to: ${roleToUse}`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Target role analysis failed.");
    } finally {
      setAnalyzingRole(false);
    }
  };
  useEffect(() => {
    const file = files[0];
    setPreviewUrl("");
    setPreviewText("");
    if (!file) return;
    if (
      file.type === "application/pdf" ||
      file.name.toLowerCase().endsWith(".pdf")
    ) {
      const url = URL.createObjectURL(file);
      setPreviewUrl(url);
      return () => URL.revokeObjectURL(url);
    }
    if (file.name.toLowerCase().endsWith(".txt")) {
      let active = true;
      void file.text().then((value) => {
        if (active) setPreviewText(value.slice(0, 18000));
      });
      return () => {
        active = false;
      };
    }
    setPreviewText(
      "DOCX preview is unavailable in-browser. Upload the file to extract content with the configured backend.",
    );
  }, [files]);
  const addFiles = (incoming: FileList | null) => {
    if (!incoming?.length) return;
    const selected = Array.from(incoming);
    const valid = selected.filter(
      (file) =>
        file.size > 0 &&
        /\.(pdf|docx|txt)$/i.test(file.name) &&
        file.size <= 20 * 1024 * 1024,
    );
    const bad = selected.length - valid.length;
    setFiles((current) => [...current, ...valid].slice(0, 5));
    setProgress(0);
    setResults([]);
    setError(
      bad
        ? "Use non-empty PDF, DOCX or TXT files under 20 MB each; at most five files can be queued."
        : "",
    );
  };
  const parse = async () => {
    if (!files.length) {
      setError("Choose at least one supported resume file first.");
      return;
    }
    setError("");
    setBusy(true);
    setProgress(8);
    try {
      if (apiMode === "mock") {
        for (const step of [26, 48, 72, 100]) {
          await new Promise((resolve) => window.setTimeout(resolve, 300));
          setProgress(step);
        }
        setResults([
          {
            id: "resume-sample-01",
            status: "sample_parsed",
            skills: skills.slice(0, 7).map((skill) => ({
              name: skill.name,
              evidence: skill.evidence,
              section: "Sample resume",
            })),
          },
        ]);
      } else {
        const uploaded: ResumeUploadResult[] = [];
        for (let index = 0; index < files.length; index += 1) {
          const form = new FormData();
          form.append("file", files[index]!);
          const result = await apiRequest<ResumeUploadResult>("/resumes", {
            method: "POST",
            body: form,
          });
          uploaded.push(result);
          const resumeId = result.resume_id ?? result.id;
          if (resumeId) {
            setActiveResumeId(resumeId);
            window.sessionStorage.setItem("skillora-active-resume", resumeId);
          }
          setProgress(Math.round(((index + 1) / files.length) * 100));
          setResults([...uploaded]);
        }
      }
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Resume upload failed.",
      );
    } finally {
      setBusy(false);
    }
  };
  const preview = files[0] ? (
    previewUrl ? (
      <iframe
        src={previewUrl}
        title={`Preview of ${files[0].name}`}
        className="resume-preview-frame"
      />
    ) : (
      <pre className="resume-preview-text">
        {previewText ||
          (files[0].name.toLowerCase().endsWith(".docx")
            ? "DOCX preview is not available in-browser."
            : "Reading text preview…")}
      </pre>
    )
  ) : (
    <div className="resume-preview-empty">
      <FileText size={22} />
      <strong>Select a PDF or TXT file</strong>
      <span>The local preview stays in this browser.</span>
    </div>
  );
  return (
    <>
      <Header
        title="Bring the evidence."
        eyebrow="RESUME INGESTION"
        description={
          apiMode === "mock"
            ? "Preview PDF/TXT files locally. Parsing is a deterministic sample; files are never uploaded in mock mode."
            : "Upload supported files to the configured parser. PDFs and text files can be previewed before submission."
        }
      />
      <div className="resume-layout">
        <GlassEffect
          className={`upload-drop ${drag ? "dragging" : ""}`}
          onDragOver={(event) => {
            event.preventDefault();
            setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDrag(false);
            addFiles(event.dataTransfer.files);
          }}
        >
          <div className="upload-icon">
            <Upload size={22} />
          </div>
          <h2>Drop resume files here</h2>
          <p>PDF, DOCX or TXT · 20 MB per file · up to 5 files</p>
          <label className="btn btn-ghost file-picker">
            Browse files
            <input
              type="file"
              accept=".pdf,.docx,.txt,application/pdf"
              multiple
              onChange={(event) => {
                addFiles(event.target.files);
                event.currentTarget.value = "";
              }}
            />
          </label>
          <span className="upload-privacy">
            <ShieldCheck size={14} />
            {apiMode === "mock"
              ? "Browser-only · mock parsing"
              : "Uploaded to configured service"}
          </span>
        </GlassEffect>
        <GlassEffect className="resume-help">
          <span className="eyebrow">WHAT GETS EXTRACTED</span>
          <div className="extract-step">
            <b>01</b>
            <span>
              <strong>Sections</strong>
              <small>Experience · education · projects</small>
            </span>
          </div>
          <div className="extract-step">
            <b>02</b>
            <span>
              <strong>Taxonomy skills</strong>
              <small>Mapped to a shared skill vocabulary</small>
            </span>
          </div>
          <div className="extract-step">
            <b>03</b>
            <span>
              <strong>Evidence links</strong>
              <small>Each skill points back to a source section</small>
            </span>
          </div>
          <div className="privacy-note">
            {apiMode === "mock"
              ? "No file leaves this browser in mock mode."
              : "Uploads are sent only to the API URL you configured."}
          </div>
        </GlassEffect>
      </div>
      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}
      {files.length > 0 && (
        <GlassEffect className="file-queue">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">FILE QUEUE · {files.length}/5</span>
              <h2>
                {done
                  ? apiMode === "mock"
                    ? "Sample parse complete"
                    : "Upload accepted"
                  : "Ready to process"}
              </h2>
            </div>
            <button
              className="btn btn-primary"
              type="button"
              onClick={() => void parse()}
              disabled={busy}
            >
              {busy
                ? "Processing…"
                : done
                  ? "Run again"
                  : apiMode === "mock"
                    ? "Parse sample"
                    : "Upload resume"}{" "}
              <ArrowRight size={14} />
            </button>
          </div>
          {files.map((file) => (
            <div className="file-row" key={`${file.name}-${file.size}`}>
              <FileText size={18} />
              <span>
                <strong>{file.name}</strong>
                <small>
                  {(file.size / 1024).toFixed(0)} KB · {file.type || "file"}
                </small>
              </span>
              <button
                type="button"
                title="Remove file"
                aria-label={`Remove ${file.name}`}
                onClick={() => {
                  setFiles((current) =>
                    current.filter((item) => item !== file),
                  );
                  setProgress(0);
                  setResults([]);
                }}
              >
                <X size={15} />
              </button>
            </div>
          ))}
          {progress > 0 && (
            <div className="upload-progress" aria-live="polite">
              <div>
                <span>
                  {done
                    ? apiMode === "mock"
                      ? "SAMPLE EXTRACTION READY"
                      : "UPLOAD COMPLETE"
                    : busy
                      ? "PROCESSING FILES"
                      : "READY"}
                </span>
                <strong>{progress}%</strong>
              </div>
              <i>
                <b style={{ width: `${progress}%` }} />
              </i>
            </div>
          )}
        </GlassEffect>
      )}
      <div className="resume-live-preview">
        <GlassEffect className="resume-preview-card">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">SOURCE PREVIEW</span>
              <h2>{files[0]?.name ?? "Your file"}</h2>
            </div>
            <Label>
              {files[0]?.name.toLowerCase().endsWith(".pdf")
                ? "PDF"
                : files[0]?.name.toLowerCase().endsWith(".txt")
                  ? "TEXT"
                  : "LOCAL"}
            </Label>
          </div>
          {preview}
        </GlassEffect>
        <GlassEffect className="resume-example">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">
                {done ? "PARSED SECTIONS" : "PROFILE PREVIEW"}
              </span>
              <h2>
                {done
                  ? apiMode === "mock"
                    ? "Illustrative parse result"
                    : "Server response"
                  : "Structured profile"}
              </h2>
            </div>
            <Label>{apiMode === "mock" ? "Sample data" : "API response"}</Label>
          </div>
          {apiMode === "mock" ? (
            <div className="parsed-sections">
              <div>
                <b>PROFILE</b>
                <strong>Alex Morgan</strong>
                <small>Software Engineer · 4 years sample experience</small>
              </div>
              <div>
                <b>EXPERIENCE</b>
                <strong>Northstar · Product Engineering</strong>
                <small>Built a customer-facing metrics dashboard</small>
              </div>
              <div>
                <b>SKILLS EXTRACTED</b>
                <span className="skill-chips">
                  {(
                    results[0]?.skills ??
                    skills.slice(0, 7).map((skill) => ({
                      name: skill.name,
                      skill: skill.name,
                      evidence: skill.evidence,
                    }))
                  ).map((skill, index) => (
                    <i
                      key={`${skill.name ?? skill.skill}-${index}`}
                      title={skill.evidence}
                    >
                      {skill.name ?? skill.skill}
                    </i>
                  ))}
                </span>
              </div>
              <div>
                <b>EVIDENCE STATUS</b>
                <strong>14 skills with traceable examples</strong>
                <small>
                  4 need stronger or more recent supporting evidence
                </small>
              </div>
            </div>
          ) : results.length ? (
            <div className="parsed-sections">
              {results.map((result, index) => (
                <div key={`${result.id ?? result.resume_id ?? index}`}>
                  <b>{result.filename ?? files[index]?.name ?? "RESUME"}</b>
                  <strong>{result.status ?? "Upload received"}</strong>
                  <small>
                    {result.resume_id ?? result.id ?? "No resume ID returned"}
                  </small>
                  {!!result.skills?.length && (
                    <span className="skill-chips">
                      {result.skills.map((skill, skillIndex) => (
                        <i
                          key={`${skill.name ?? skill.skill}-${skillIndex}`}
                          title={skill.evidence}
                        >
                          {skill.name ?? skill.skill}
                        </i>
                      ))}
                    </span>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <div className="resume-preview-empty">
              <span>
                After upload, API-returned sections and evidence appear here.
              </span>
            </div>
          )}
          {(done || results.length > 0) && (
            <div style={{ marginTop: "1rem", paddingTop: "0.85rem", borderTop: "1px solid var(--line)" }}>
              <span className="eyebrow">SELECT TARGET CAREER ROLE</span>
              <p style={{ fontSize: "12.5px", color: "#a2a4b2", margin: "4px 0 8px" }}>
                Choose your target career role to benchmark extracted skills against live market requirements.
              </p>
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
                <input
                  className="input"
                  list="resume-target-roles-list"
                  value={targetRole}
                  onChange={(e) => setTargetRole(e.target.value)}
                  placeholder="e.g. Data Engineer or Full Stack Engineer"
                  style={{ flex: "1 1 220px", minWidth: 180 }}
                />
                <datalist id="resume-target-roles-list">
                  {availableRoles.map((r) => (
                    <option key={r.title} value={r.title}>
                      {r.category ? `${r.title} (${r.category})` : r.title}
                    </option>
                  ))}
                </datalist>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={analyzingRole || (!targetRole.trim() && !availableRoles[0])}
                  onClick={() => void handleRunTargetAnalysis(targetRole || availableRoles[0]?.title || "")}
                >
                  <Sparkles size={14} />
                  {analyzingRole ? "Analyzing target role…" : "Analyze fit for target role"}
                </button>
              </div>
              {analysisSuccess && (
                <p className="inline-status" style={{ marginTop: "6px" }} role="status">
                  {analysisSuccess}
                </p>
              )}
              {availableRoles.length > 0 && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", marginTop: "0.6rem" }}>
                  {availableRoles.slice(0, 6).map((r) => (
                    <button
                      key={r.title}
                      type="button"
                      className={`chip ${targetRole.toLowerCase() === r.title.toLowerCase() ? "active" : ""}`}
                      onClick={() => {
                        setTargetRole(r.title);
                        void handleRunTargetAnalysis(r.title);
                      }}
                    >
                      {r.title}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
          <Link href="/profile" className="text-link">
            Review the full profile <ArrowRight size={14} />
          </Link>
        </GlassEffect>
      </div>
    </>
  );
}
type ProfileSkillRecord = {
  id?: string;
  skill_id?: string;
  name: string;
  category?: string;
  level?: number;
  proficiency?: number;
  required?: number;
  target_level?: number;
  criticality?: string;
  evidence?: string;
  confidence?: number;
};
type ProfileResumeRecord = {
  id?: string;
  resume_id?: string;
  filename?: string;
  skills?: ProfileSkillRecord[];
  education?: string | string[];
  experience?: string | string[];
  projects?: string | string[];
  overall_readiness?: number;
};
type DisplaySkill = {
  id: string;
  name: string;
  category: string;
  level: number;
  required: number;
  criticality: string;
  evidence: string;
  confidence?: number;
};
const sampleProfileResumes: ProfileResumeRecord[] = [
  {
    id: "resume-sample-01",
    skills: skills.map((skill) => ({
      id: skill.name.toLowerCase().replace(/[^a-z0-9]+/g, "-"),
      name: skill.name,
      category: skill.category,
      level: skill.level,
      proficiency: skill.level,
      required: skill.required,
      criticality: skill.criticality,
      evidence: skill.evidence,
    })),
    education: "BS · Computer Science · sample university · 2021",
    experience:
      "Software Engineer · 4 years · product systems and cloud services",
    projects: "Metrics dashboard · React · TypeScript · API integration",
    overall_readiness: overallReadiness,
  },
];
function displayProfileValue(
  value: string | string[] | undefined,
  fallback: string,
) {
  return Array.isArray(value)
    ? value.join(" · ") || fallback
    : value || fallback;
}

function ProfileScreen() {
  const queryClient = useQueryClient();
  const {
    data: resumeRows,
    isLoading,
    error,
  } = useSkilloraResource<ProfileResumeRecord[]>(
    "profile-resumes",
    "/resumes",
    sampleProfileResumes,
  );
  const { data: candidateProfile } = useSkilloraResource<CandidateProfilePayload>(
    "profile-data",
    "/profile",
    null as any,
  );
  const [levels, setLevels] = useState<Record<string, number>>(() =>
    apiMode === "mock"
      ? Object.fromEntries(skills.map((skill) => [skill.name, skill.level]))
      : {},
  );
  const [confirmedSkills, setConfirmedSkills] = useState<ConfirmedSkillRecord[]>([]);
  const handleConfirmedSkillsChanged = useCallback((skills: ConfirmedSkillRecord[]) => {
    setConfirmedSkills(skills);
  }, []);
  const [saved, setSaved] = useState(true);
  const [saving, setSaving] = useState("");
  const [saveError, setSaveError] = useState("");
  const [selected, setSelected] = useState("all");
  const [storedResumeId, setStoredResumeId] = useState("");
  const [liveDelta, setLiveDelta] = useState<number | null>(null);
  const [liveReadiness, setLiveReadiness] = useState<number | null>(null);
  const debounceTimers = useRef<Record<string, number>>({});
  const initialized = useRef(false);

  useEffect(() => {
    if (candidateProfile?.user_confirmed_skills) {
      setConfirmedSkills(candidateProfile.user_confirmed_skills);
    }
  }, [candidateProfile]);

  useEffect(() => {
    if (apiMode === "live")
      setStoredResumeId(
        window.sessionStorage.getItem("skillora-active-resume") ?? "",
      );
    const timers = debounceTimers.current;
    return () =>
      Object.values(timers).forEach((timer) => window.clearTimeout(timer));
  }, []);
  const resume =
    (resumeRows ?? []).find(
      (row) => (row.resume_id ?? row.id) === storedResumeId,
    ) ?? resumeRows?.[0];
  const activeResumeId =
    apiMode === "mock"
      ? "resume-sample-01"
      : storedResumeId || resume?.resume_id || resume?.id || "";
  const profileSkills = useMemo<DisplaySkill[]>(() => {
    const source: ProfileSkillRecord[] =
      apiMode === "mock"
        ? skills.map((skill) => ({
            id: skill.name.toLowerCase().replace(/[^a-z0-9]+/g, "-"),
            name: skill.name,
            category: skill.category,
            level: skill.level,
            required: skill.required,
            criticality: skill.criticality,
            evidence: skill.evidence,
          }))
        : (resume?.skills ?? []);
    return source
      .filter((item) => Boolean(item.name))
      .map((item) => ({
        id:
          item.id ??
          item.skill_id ??
          item.name.toLowerCase().replace(/[^a-z0-9]+/g, "-"),
        name: item.name,
        category: item.category ?? "Uncategorized",
        level: item.level ?? item.proficiency ?? 0,
        required: item.required ?? item.target_level ?? 0,
        criticality: item.criticality ?? "Unclassified",
        evidence: item.evidence ?? "No evidence excerpt returned.",
        confidence: item.confidence,
      }));
  }, [resume]);
  useEffect(() => {
    if (profileSkills.length && !initialized.current) {
      setLevels(
        Object.fromEntries(
          profileSkills.map((skill) => [skill.name, skill.level]),
        ),
      );
      initialized.current = true;
    }
  }, [profileSkills]);

  const uniqueConfirmedCount = useMemo(() => {
    const resumeSkillNames = new Set(profileSkills.map((s) => s.name.toLowerCase()));
    return (confirmedSkills || []).filter(
      (cs) => !resumeSkillNames.has(cs.skill_name.toLowerCase()),
    ).length;
  }, [profileSkills, confirmedSkills]);

  const totalTaxonomySkills = profileSkills.length + uniqueConfirmedCount;


  if (apiMode === "live" && !resumeRows)
    return (
      <>
        <Header
          title="Make your evidence legible."
          eyebrow="PROFILE & SKILLS"
          description="Profile and extracted skill details are read from the configured resume API."
        />
        <CandidateProfilePanel
          onResumeSelected={(rid) => {
            initialized.current = false;
            setStoredResumeId(rid);
          }}
          onConfirmedSkillsChanged={handleConfirmedSkillsChanged}
        />
        <GlassEffect
          className="live-resource-state"
          role={error ? "alert" : "status"}
        >
          <span className="eyebrow">
            {error ? "PROFILE UNAVAILABLE" : "LOADING PROFILE"}
          </span>
          <p>
            {error instanceof Error
              ? error.message
              : isLoading
                ? "Fetching resumes and extracted skills…"
                : "No resume profile was returned."}
          </p>
          <Link href="/resume" className="btn btn-ghost">
            Upload a resume <ArrowRight size={14} />
          </Link>
        </GlassEffect>
      </>
    );
  if (apiMode === "live" && !profileSkills.length)
    return (
      <>
        <Header
          title="Make your evidence legible."
          eyebrow="PROFILE & SKILLS"
          description="No extracted skills were returned for this profile."
        />
        <CandidateProfilePanel
          onResumeSelected={(rid) => {
            initialized.current = false;
            setStoredResumeId(rid);
          }}
          onConfirmedSkillsChanged={handleConfirmedSkillsChanged}
        />
        <GlassEffect className="live-resource-state">
          <span className="eyebrow">NO SKILL RECORDS</span>
          <p>Upload or parse a resume before editing proficiency.</p>
          <Link href="/resume" className="btn btn-ghost">
            Open resume upload <ArrowRight size={14} />
          </Link>
        </GlassEffect>
      </>
    );
  const baseline =
    profileSkills.reduce((sum, skill) => sum + skill.level, 0) /
    Math.max(1, profileSkills.length);
  const current =
    profileSkills.reduce(
      (sum, skill) => sum + (levels[skill.name] ?? skill.level),
      0,
    ) / Math.max(1, profileSkills.length);
  const mockDelta = Math.round((current - baseline) * 0.24);
  const baseReadiness = resume?.overall_readiness;
  const displayReadiness =
    apiMode === "mock"
      ? Math.min(91, overallReadiness + mockDelta)
      : liveReadiness !== null
        ? liveReadiness
        : baseReadiness === undefined
          ? undefined
          : Math.max(
              0,
              Math.min(100, baseReadiness + (liveDelta ?? 0)),
            );
  const confidenceValues = profileSkills
    .map((skill) => skill.confidence)
    .filter((value): value is number => value !== undefined && value !== null);
  const rawConfidenceAvg = confidenceValues.length
    ? confidenceValues.reduce((sum, value) => sum + value, 0) / confidenceValues.length
    : 0;
  const scaledConfidence = rawConfidenceAvg <= 1.0 ? rawConfidenceAvg * 100 : rawConfidenceAvg;
  const confidence = confidenceValues.length
    ? `${Math.round(scaledConfidence)}%`
    : "—";



  const categories = [
    "all",
    ...new Set(profileSkills.map((skill) => skill.category)),
  ];
  const visible =
    selected === "all"
      ? profileSkills
      : profileSkills.filter((skill) => skill.category === selected);
  const saveAll = async () => {
    if (apiMode === "live" && !activeResumeId) {
      setSaveError("Upload a resume before saving proficiency.");
      return;
    }
    setSaveError("");
    setSaving("all");
    try {
      if (apiMode === "live") {
        const response = await apiRequest<{
          readiness_delta?: number;
          overall_readiness?: number;
          new_readiness?: number;
        }>(
          `/resumes/${encodeURIComponent(activeResumeId)}/proficiencies`,
          {
            method: "PUT",
            body: JSON.stringify({
              proficiencies: profileSkills.map((skill) => ({
                skill_id: skill.id,
                proficiency: levels[skill.name] ?? skill.level,
              })),
            }),
          },
        );
        const deltaVal = (response as any)?.data?.readiness_delta ?? response?.readiness_delta ?? 0;
        const overallVal = (response as any)?.data?.overall_readiness ?? response?.overall_readiness ?? (response as any)?.data?.new_readiness ?? response?.new_readiness ?? null;
        setLiveDelta(deltaVal);
        if (overallVal !== null) setLiveReadiness(overallVal);
        await queryClient.invalidateQueries({ queryKey: ["skillora", "profile-resumes"] });
        await queryClient.invalidateQueries({ queryKey: ["skillora", "profile-data"] });
        await queryClient.invalidateQueries({ queryKey: ["skillora", "dashboard"] });
      }
      setSaved(true);
    } catch (error) {
      setSaveError(
        error instanceof Error ? error.message : "Could not save profile.",
      );
    } finally {
      setSaving("");
    }
  };
  const updateLevel = (skill: DisplaySkill, value: number) => {
    setLevels((currentLevels) => ({ ...currentLevels, [skill.name]: value }));
    setSaved(false);
    setSaveError("");
    if (apiMode === "live") {
      if (!activeResumeId) {
        setSaveError("Upload a resume before saving proficiency.");
        return;
      }
      const key = skill.name;
      if (debounceTimers.current[key])
        window.clearTimeout(debounceTimers.current[key]!);
      debounceTimers.current[key] = window.setTimeout(async () => {
        setSaving(skill.name);
        try {
          const response = await apiRequest<{
            readiness_delta?: number;
            overall_readiness?: number;
            new_readiness?: number;
          }>(
            `/resumes/${encodeURIComponent(activeResumeId)}/skills/${encodeURIComponent(skill.id)}/proficiency`,
            { method: "PATCH", body: JSON.stringify({ proficiency: value }) },
          );
          const deltaVal = (response as any)?.data?.readiness_delta ?? response?.readiness_delta ?? 0;
          const overallVal = (response as any)?.data?.overall_readiness ?? response?.overall_readiness ?? (response as any)?.data?.new_readiness ?? response?.new_readiness ?? null;
          setLiveDelta(deltaVal);
          if (overallVal !== null) setLiveReadiness(overallVal);
          setSaved(true);
          await queryClient.invalidateQueries({ queryKey: ["skillora", "profile-resumes"] });
          await queryClient.invalidateQueries({ queryKey: ["skillora", "dashboard"] });
        } catch (error) {
          setSaveError(
            error instanceof Error
              ? error.message
              : "The change could not be saved. Use Save profile to retry.",
          );
        } finally {
          setSaving("");
        }
      }, 500);
    }
  };
  return (
    <>
      <Header
        title="Make your evidence legible."
        eyebrow="PROFILE & SKILLS"
        description={
          apiMode === "mock"
            ? "Adjust illustrative self-reported proficiency to see an example readiness delta."
            : "Proficiency changes update optimistically, then save to the configured resume API."
        }
        action={
          <button
            className="btn btn-primary"
            type="button"
            onClick={() => void saveAll()}
            disabled={
              saving === "all" || (apiMode === "live" && !activeResumeId)
            }
          >
            <Check size={14} />{" "}
            {saving === "all"
              ? "Saving…"
              : saved
                ? "All changes saved"
                : "Save profile"}
          </button>
        }
      />
      {saveError && (
        <p className="inline-error" role="alert">
          {saveError}
        </p>
      )}
      <CandidateProfilePanel
        onResumeSelected={(rid) => {
          initialized.current = false;
          setStoredResumeId(rid);
        }}
        onConfirmedSkillsChanged={handleConfirmedSkillsChanged}
      />
      <div className="screen-metrics profile-metrics">
        <Metric
          label="READINESS SCENARIO"
          value={displayReadiness ?? "—"}
          suffix={displayReadiness === undefined ? "" : "%"}
          detail={
            apiMode === "mock"
              ? `${mockDelta >= 0 ? "+" : ""}${mockDelta} points vs. sample baseline`
              : liveDelta === null
                ? "Verified baseline · 0 pt delta"
                : liveDelta === 0
                  ? "0 pt delta vs. baseline (unchanged)"
                  : `${liveDelta > 0 ? "+" : ""}${liveDelta} points vs. baseline`
          }
          accent="teal"
        />
        <Metric
          label="SKILL TAXONOMY"
          value={totalTaxonomySkills}
          detail={
            apiMode === "mock"
              ? "Sample skills shown"
              : uniqueConfirmedCount > 0
                ? `${profileSkills.length} resume · ${uniqueConfirmedCount} confirmed`
                : "API-returned skill records"
          }
          accent="blue"
        />
        <Metric
          label="EVIDENCE CONFIDENCE"
          value={confidence}
          detail={
            apiMode === "mock"
              ? "Illustrative sample estimate"
              : "Calculated from returned values"
          }
          accent="purple"
        />
        <Metric
          label="PROFILE STATUS"
          value={
            saving && saving !== "all"
              ? "SAVING"
              : saveError
                ? "ERROR"
                : !saved
                  ? "UNSAVED"
                  : resume
                    ? "READY"
                    : "INCOMPLETE"
          }
          detail={
            apiMode === "mock"
              ? "Sample candidate record"
              : (resume?.filename ?? activeResumeId ?? "No active resume")
          }
          accent="amber"
        />
      </div>
      <GlassEffect className="profile-card">
        <div className="panel-heading">
          <div>
            <span className="eyebrow">TAXONOMY SKILLS · SELF-REPORTED</span>
            <h2>Proficiency with evidence cues</h2>
          </div>
          <label className="filter-wrap">
            <Filter size={14} />
            <select
              aria-label="Filter by skill category"
              value={selected}
              onChange={(event) => setSelected(event.target.value)}
            >
              {categories.map((category) => (
                <option value={category} key={category}>
                  {category === "all" ? "All categories" : category}
                </option>
              ))}
            </select>
            <ChevronDown size={13} />
          </label>
        </div>
        <div className="profile-skill-header">
          <span>SKILL</span>
          <span>CATEGORY</span>
          <span>EXAMPLE EVIDENCE</span>
          <span>LEVEL / REQUIRED</span>
        </div>
        {visible.map((skill, index) => {
          const level = levels[skill.name] ?? skill.level;
          const confidenceCue =
            skill.confidence === undefined
              ? apiMode === "mock"
                ? level >= 75
                  ? "HIGH"
                  : level >= 55
                    ? "MEDIUM"
                    : "LOW"
                : "NOT RETURNED"
              : `${skill.confidence}%`;
          const previous = visible[index - 1];
          return (
            <Fragment key={skill.id}>
              {(!previous || previous.category !== skill.category) && (
                <div className="profile-category-heading">
                  <span>{skill.category}</span>
                  <small>SKILL TAXONOMY GROUP</small>
                </div>
              )}
              <div className="profile-skill-row">
                <span className="profile-skill-name">
                  <strong>{skill.name}</strong>
                  <span className="profile-skill-meta">
                    {skill.criticality} · cue {confidenceCue}
                  </span>
                </span>
                <span className="profile-skill-category">
                  <span className="badge badge-cyber">{skill.category}</span>
                </span>
                <span className="profile-evidence">{skill.evidence}</span>
                <span className="skill-adjust">
                  <div className="skill-adjust-label">
                    <strong>{level}</strong>
                    <small>
                      of 100 ·{" "}
                      {skill.required
                        ? `role target ${skill.required}`
                        : "no role target returned"}
                    </small>
                  </div>
                  <div className="skill-range-wrap">
                    <input
                      type="range"
                      min="0"
                      max="100"
                      step="1"
                      value={level}
                      aria-label={`${skill.name} proficiency, ${level} of 100`}
                      aria-valuenow={level}
                      aria-valuetext={`${level} out of 100`}
                      title={`You listed ${skill.name} — how would you rate your proficiency?`}
                      style={{ "--skill-level": `${level}%` } as CSSProperties}
                      onChange={(event) =>
                        updateLevel(skill, Number(event.target.value))
                      }
                    />
                    <div className="range-ticks">
                      <span className="tick">0</span>
                      <span className="tick">25</span>
                      <span className="tick">50</span>
                      <span className="tick">75</span>
                      <span className="tick">100</span>
                    </div>
                  </div>
                </span>
              </div>
            </Fragment>
          );
        })}
        <div className="profile-foot">
          <span>
            {apiMode === "mock"
              ? "SAMPLE RESUME EVIDENCE · USER-EDITABLE LEVELS"
              : "EVIDENCE IS RETURNED BY THE PROFILE API · USER-EDITABLE LEVELS"}
          </span>
          <Link href="/workspace" className="text-link">
            Re-run analysis <Sparkles size={14} />
          </Link>
        </div>
      </GlassEffect>
      <div className="profile-bottom">
        <GlassEffect>
          <span className="eyebrow">EDUCATION</span>
          <h3>
            {displayProfileValue(
              resume?.education,
              apiMode === "mock" ? "BS · Computer Science" : "Not returned",
            )}
          </h3>
          <p>
            {apiMode === "mock"
              ? "Sample education record"
              : "API profile field"}
          </p>
        </GlassEffect>
        <GlassEffect>
          <span className="eyebrow">EXPERIENCE</span>
          <h3>
            {displayProfileValue(
              resume?.experience,
              apiMode === "mock"
                ? "Software Engineer · 4 years"
                : "Not returned",
            )}
          </h3>
          <p>
            {apiMode === "mock"
              ? "Product systems · cloud services"
              : "API profile field"}
          </p>
        </GlassEffect>
        <GlassEffect>
          <span className="eyebrow">PROJECTS</span>
          <h3>
            {displayProfileValue(
              resume?.projects,
              apiMode === "mock" ? "Metrics dashboard" : "Not returned",
            )}
          </h3>
          <p>
            {apiMode === "mock"
              ? "React · TypeScript · API integration"
              : "API profile field"}
          </p>
        </GlassEffect>
      </div>
      <FeedbackWidget
        targetType="extraction"
        targetId={resume?.id}
        label="Rate resume skill extraction accuracy"
      />
    </>
  );
}
type ApiJobView = Partial<Job> & {
  id: string;
  title: string;
  required_skills?: string[];
  salary_band?: string;
  compatibility?: number;
  match_score?: number;
};

function JobsScreen({
  detail = false,
  compare = false,
  itemId,
}: {
  detail?: boolean;
  compare?: boolean;
  itemId?: string;
}) {
  const [query, setQuery] = useState("");
  const [location, setLocation] = useState("");
  const [remoteOnly, setRemoteOnly] = useState(false);
  const [source, setSource] = useState("all");
  const {
    data: apiJobs,
    isLoading,
    error,
  } = useSkilloraResource<ApiJobView[]>("jobs", "/jobs", jobs);
  const availableJobs: Job[] = (apiJobs ?? []).map((item) => ({
    ...jobs[0]!,
    ...item,
    company: item.company ?? "Company not supplied",
    location: item.location ?? "Location not supplied",
    remote: item.remote ?? false,
    source: item.source ?? "Arbeitnow",
    match: item.match ?? item.compatibility ?? item.match_score ?? 0,
    salary: item.salary ?? item.salary_band ?? "Not provided",
    trend: item.trend ?? "No demand data supplied",
    skills: item.skills ?? item.required_skills ?? [],
  }));
  if (apiMode === "live" && !apiJobs)
    return (
      <>
        <Header
          title="Roles with their context."
          eyebrow="LIVE JOBS"
          description="Job search results are requested from the configured service."
        />
        <GlassEffect
          className="live-resource-state"
          role={error ? "alert" : "status"}
        >
          <span className="eyebrow">
            {error ? "JOB FEED UNAVAILABLE" : "LOADING JOBS"}
          </span>
          <p>
            {error instanceof Error
              ? error.message
              : isLoading
                ? "Fetching roles from the configured API…"
                : "The API did not return a job list."}
          </p>
        </GlassEffect>
      </>
    );
  if (compare) return <JobCompare availableJobs={availableJobs} />;
  const filtered = availableJobs.filter(
    (job) =>
      `${job.title} ${job.company} ${job.skills.join(" ")}`
        .toLowerCase()
        .includes(query.toLowerCase()) &&
      job.location.toLowerCase().includes(location.toLowerCase()) &&
      (!remoteOnly || job.remote) &&
      (source === "all" || job.source.toLowerCase() === source),
  );
  const selectedJob = availableJobs.find((job) => job.id === itemId);
  if (detail && apiMode === "live" && !selectedJob)
    return (
      <>
        <Header
          title="Role not found."
          eyebrow="LIVE JOB DETAIL"
          description="This job ID was not returned by the configured API."
          action={
            <Link href="/jobs" className="btn btn-ghost">
              Back to roles <ArrowRight size={14} />
            </Link>
          }
        />
      </>
    );
  const role = selectedJob ?? availableJobs[0] ?? jobs[0]!;
  if (detail)
    return (
      <>
        <Header
          title={role.title}
          eyebrow={`${apiMode === "mock" ? "SAMPLE ROLE" : "LIVE JOB"} · ${role.source.toUpperCase()}`}
          description={`${role.company} · ${role.location} · ${role.remote ? "Remote" : "On-site/hybrid"}`}
          action={
            <Link href="/jobs/compare" className="btn btn-ghost">
              Compare roles <ArrowRight size={14} />
            </Link>
          }
        />
        <div className="job-detail-grid">
          <GlassEffect className="job-detail-main">
            <div className="job-detail-score">
              <div>
                <span className="eyebrow">OVERALL COMPATIBILITY</span>
                <MiniScore value={role.match} />
                <strong>
                  {role.match}
                  <small>%</small>
                </strong>
                <span>
                  {apiMode === "mock"
                    ? "EXPLAINABLE SAMPLE INDICATOR"
                    : "API-REPORTED COMPATIBILITY"}
                </span>
              </div>
              <div className="match-bar">
                <i style={{ width: `${role.match}%` }} />
              </div>
            </div>
            <div className="job-copy">
              <span className="eyebrow">ROLE SUMMARY</span>
              <p>
                {apiMode === "mock"
                  ? "This is a fabricated demonstration listing. Role requirements, company, compensation and demand signals are sample values—not a live job feed."
                  : "This detail is provided by the configured job API. Check the source listing before relying on requirements or compensation."}
              </p>
              <h2>What aligns</h2>
              <p>
                {role.skills.slice(0, 2).join(" and ")}{" "}
                {role.skills.length
                  ? "appear in the role requirements. The compatibility indicator is API-reported."
                  : "requirements were returned by the API."}
              </p>
              <h2>Role details</h2>
              <p>
                {role.salary} · {role.trend}
              </p>
              <div className="skill-chips">
                {role.skills.map((skill) => (
                  <i key={skill}>{skill}</i>
                ))}
              </div>
            </div>
          </GlassEffect>
          <GlassEffect className="job-skills-card">
            <div>
              <span className="eyebrow">REQUIREMENTS</span>
              <h2>Required skills</h2>
              {role.skills.map((name, index) => (
                <span className="job-requirement" key={name}>
                  <Check size={13} />
                  <b>{name}</b>
                  <small>
                    {index === 0 && apiMode === "mock"
                      ? "STRONG SIGNAL"
                      : "REVIEW EVIDENCE"}
                  </small>
                </span>
              ))}
            </div>
            <div>
              <span className="eyebrow">PREFERRED</span>
              <p>
                {apiMode === "mock"
                  ? "System design · cloud deployment · production testing"
                  : "No separate preferred skills returned."}
              </p>
            </div>
            <Link className="btn btn-primary" href="/analyzer">
              Analyze fit <ArrowRight size={14} />
            </Link>
            <small className="muted-label">Not a hiring recommendation.</small>
          </GlassEffect>
        </div>
      </>
    );
  return (
    <>
      <Header
        title="Roles with their context."
        eyebrow={
          apiMode === "mock"
            ? "LIVE JOBS · SAMPLE FEED"
            : "LIVE JOBS · API FEED"
        }
        description={
          apiMode === "mock"
            ? "Explore twelve illustrative listings, filter by role and location, and inspect the sample five-dimension fit signal."
            : "Search returned roles by title, company and location, then inspect API-reported compatibility."
        }
        action={
          <Link href="/jobs/compare" className="btn btn-ghost">
            Compare jobs <ArrowRight size={14} />
          </Link>
        }
      />
      <GlassEffect className="jobs-filter">
        <label>
          <Search size={15} />
          <input
            aria-label="Search titles, companies or skills"
            placeholder="Role, company or skill"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
        </label>
        <label>
          <MapPin size={15} />
          <input
            aria-label="Filter by location"
            placeholder="Location"
            value={location}
            onChange={(event) => setLocation(event.target.value)}
          />
        </label>
        <label className="filter-wrap source-select">
          <select
            value={source}
            onChange={(event) => setSource(event.target.value)}
            aria-label="Choose job source"
          >
            <option value="all">All sources</option>
            <option value="arbeitnow">Arbeitnow</option>
            <option value="adzuna">Adzuna</option>
          </select>
          <ChevronDown size={13} />
        </label>
        <label className="toggle-label">
          <input
            type="checkbox"
            checked={remoteOnly}
            onChange={(event) => setRemoteOnly(event.target.checked)}
          />{" "}
          Remote only
        </label>
        <span className="jobs-count">
          {filtered.length} OF {availableJobs.length}{" "}
          {apiMode === "mock" ? "SAMPLE " : ""}ROLES
        </span>
      </GlassEffect>
      {filtered.length ? (
        <div className="jobs-list">
          {filtered.map((job) => (
            <GlassEffect className="job-card" key={job.id}>
              <div className="job-card-top">
                <span className="source-badge">
                  {job.source} {apiMode === "mock" ? "· DEMO" : "· API"}
                </span>
                <span className="job-trend">{job.trend}</span>
              </div>
              <Link href={`/jobs/${job.id}`} className="job-card-title">
                <h2>{job.title}</h2>
                <ArrowUpRight size={16} />
              </Link>
              <p>
                {job.company} · {job.location}
              </p>
              <div className="skill-chips">
                {job.skills.map((skill) => (
                  <i key={skill}>{skill}</i>
                ))}
              </div>
              <div className="job-card-footer">
                <strong>
                  {job.salary}
                  <small>
                    {apiMode === "mock" ? "sample band" : "provided band"}
                  </small>
                </strong>
                <MiniScore value={job.match} label="Role fit" />
                <Link href={`/jobs/${job.id}`} className="text-link">
                  View role <ArrowRight size={14} />
                </Link>
              </div>
            </GlassEffect>
          ))}
        </div>
      ) : (
        <EmptyState
          title="No roles match those filters."
          detail="Try clearing the location or remote filter."
          action={
            <button
              className="btn btn-ghost"
              type="button"
              onClick={() => {
                setQuery("");
                setLocation("");
                setRemoteOnly(false);
                setSource("all");
              }}
            >
              Clear filters
            </button>
          }
        />
      )}
      <p className="screen-disclaimer">
        <ShieldCheck size={14} />
        {apiMode === "mock"
          ? "Listings, salary bands and market signals are fabricated illustrative demo data; nothing is scraped or live."
          : "Role details and salary information depend on the configured provider; verify them at the original source."}
      </p>
    </>
  );
}

type ComparedJobRecord = {
  id: string;
  title: string;
  company: string;
  location?: string;
  remote?: boolean;
  salary?: string;
  compatibility_score?: number | null;
  match?: number;
  retrieval_score?: number;
  partial?: boolean;
  unavailable_dimensions?: string[];
  dimensions?: Record<string, { value?: number | null; unavailable_reason?: string | null }>;
  matched_skills?: string[];
  partial_skills?: string[];
  missing_skills?: string[];
  skills?: string[];
  experience_evidence?: {
    candidate_years?: number | null;
    candidate_years_source?: string | null;
    job_years_required?: number | null;
  };
  limitations?: string[];
};

function JobCompare({ availableJobs = jobs }: { availableJobs?: Job[] }) {
  const [selected, setSelected] = useState(() =>
    availableJobs
      .slice(0, Math.min(3, availableJobs.length))
      .map((job) => job.id),
  );
  const [compared, setCompared] = useState<ComparedJobRecord[] | null>(null);
  const [comparing, setComparing] = useState(false);
  const [compareError, setCompareError] = useState("");

  useEffect(() => {
    if (apiMode !== "live") {
      setCompared(null);
      return;
    }
    if (selected.length < 2) {
      setCompared([]);
      return;
    }
    let active = true;
    setComparing(true);
    setCompareError("");
    apiRequest<ComparedJobRecord[]>("/jobs/compare", {
      method: "POST",
      body: JSON.stringify({ job_ids: selected }),
    })
      .then((rows) => {
        if (active) setCompared(rows);
      })
      .catch((err) => {
        if (active)
          setCompareError(
            err instanceof Error ? err.message : "Role comparison failed.",
          );
      })
      .finally(() => {
        if (active) setComparing(false);
      });
    return () => {
      active = false;
    };
  }, [selected]);

  const choices: ComparedJobRecord[] =
    apiMode === "live" && compared
      ? compared
      : availableJobs.filter((job) => selected.includes(job.id));

  const toggle = (id: string) => {
    if (selected.includes(id)) {
      if (selected.length > 2)
        setSelected(selected.filter((item) => item !== id));
    } else if (selected.length < 4) setSelected([...selected, id]);
  };
  return (
    <>
      <Header
        title="Compare the trade-offs."
        eyebrow="ROLE COMPARISON"
        description={`Select two to four ${apiMode === "mock" ? "sample " : ""}roles to compare 5-D compatibility, skill coverage and experience evidence.`}
        action={
          <Link href="/jobs" className="btn btn-ghost">
            Back to job feed <ArrowRight size={14} />
          </Link>
        }
      />
      <GlassEffect className="compare-picker">
        <span className="eyebrow">
          COMPARE ROLES · {selected.length}/4 SELECTED
        </span>
        <div>
          {availableJobs.map((job) => (
            <label className="compare-choice" key={job.id}>
              <input
                type="checkbox"
                checked={selected.includes(job.id)}
                disabled={!selected.includes(job.id) && selected.length >= 4}
                onChange={() => toggle(job.id)}
              />
              {job.title} <small>{job.company}</small>
            </label>
          ))}
        </div>
      </GlassEffect>
      {compareError && (
        <p className="inline-error" role="alert">
          {compareError}
        </p>
      )}
      {comparing && (
        <p className="panel-caption" role="status">
          Computing real 5-D compatibility comparison…
        </p>
      )}
      {choices.length < 2 && !comparing && (
        <p className="panel-caption">
          At least two roles are needed to compare. The current feed has{" "}
          {choices.length}.
        </p>
      )}
      <div className="comparison-grid">
        {choices.map((job) => {
          const scoreVal =
            job.compatibility_score !== undefined && job.compatibility_score !== null
              ? Math.round(job.compatibility_score)
              : Math.round(job.match ?? 0);
          return (
            <GlassEffect className="comparison-card" key={job.id}>
              <span className="source-badge">
                {job.remote ? "REMOTE" : "HYBRID / ON-SITE"}
                {job.partial ? " · PARTIAL" : ""}
              </span>
              <h2>{job.title}</h2>
              <p>{job.company}</p>
              <div className="comparison-score">
                <MiniScore value={scoreVal} />
                <strong>
                  {job.compatibility_score === null ? "—" : `${scoreVal}%`}
                </strong>
                <span>
                  {apiMode === "mock"
                    ? "FIT · SAMPLE"
                    : job.compatibility_score === null
                      ? "INSUFFICIENT EVIDENCE"
                      : "5-D COMPATIBILITY"}
                </span>
              </div>
              {typeof job.retrieval_score === "number" && (
                <p className="text-caption opacity-80">
                  Hybrid retrieval (RRF): {job.retrieval_score.toFixed(4)}
                </p>
              )}
              {job.experience_evidence && (
                <p className="text-caption opacity-80">
                  Experience: {job.experience_evidence.candidate_years ?? "?"}y (
                  {job.experience_evidence.candidate_years_source ?? "unknown"}) vs{" "}
                  {job.experience_evidence.job_years_required ?? "unspecified"}y req
                </p>
              )}
              <p className="compare-salary">
                {job.salary || "Salary not disclosed"}
                <small>
                  {apiMode === "mock" ? "annual sample range" : "reported range"}
                </small>
              </p>
              {job.dimensions && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.3rem", marginBottom: "0.5rem" }}>
                  {Object.entries(job.dimensions).map(([dimKey, dimVal]) => (
                    <span className="chip" key={dimKey}>
                      {dimKey.replaceAll("_", " ")}:{" "}
                      {dimVal?.value !== null && dimVal?.value !== undefined
                        ? `${Math.round(dimVal.value * 100)}%`
                        : "N/A"}
                    </span>
                  ))}
                </div>
              )}
              {job.matched_skills?.length ? (
                <>
                  <span className="eyebrow">MATCHED ({job.matched_skills.length})</span>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "0.3rem" }}>
                    {job.matched_skills.slice(0, 5).map((s) => (
                      <span className="chip active" key={`m-${s}`}>
                        {s}
                      </span>
                    ))}
                  </div>
                </>
              ) : null}
              {job.missing_skills?.length ? (
                <>
                  <span className="eyebrow">MISSING ({job.missing_skills.length})</span>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "0.3rem" }}>
                    {job.missing_skills.slice(0, 5).map((s) => (
                      <span className="chip" key={`x-${s}`}>
                        {s}
                      </span>
                    ))}
                  </div>
                </>
              ) : null}
              <span className="eyebrow">REQUIREMENTS</span>
              {(job.skills ?? []).slice(0, 6).map((skill) => (
                <span className="job-requirement" key={skill}>
                  <Check size={13} />
                  {skill}
                </span>
              ))}
              {job.limitations?.length ? (
                <p className="text-caption opacity-75 mt-1">
                  {job.limitations[0]}
                </p>
              ) : null}
              <Link className="text-link" href={`/jobs/${job.id}`}>
                Inspect role <ArrowRight size={13} />
              </Link>
            </GlassEffect>
          );
        })}
      </div>
    </>
  );
}
type ManualAnalysis = {
  id?: string;
  job_id?: string;
  analysis_id?: string | null;
  title?: string;
  company?: string | null;
  compatibility?: number | null;
  match_score?: number | null;
  partial?: boolean;
  status?: string;
  required_skills?: Array<string | { name: string; proficiency?: number }>;
  preferred_skills?: Array<string | { name: string }>;
  optional_skills?: Array<string | { name: string }>;
  tools_technologies?: string[];
  responsibilities?: string[];
  education_requirements?: string[];
  certification_requirements?: string[];
  extraction_confidence?: number | null;
  confidence_warning?: string | null;
  matched_skills?: string[];
  partial_skills?: string[];
  missing_skills?: string[];
  explanation?: string;
};
type SkillGapRecord = Skill & {
  reason_code?: string;
  explanation?: string;
  status?: string;
};
const emptySkillGaps: SkillGapRecord[] = [];

function Analyzer() {
  const [roleTitle, setRoleTitle] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [text, setText] = useState("");
  const [result, setResult] = useState(false);
  const [error, setError] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [liveAnalysis, setLiveAnalysis] = useState<ManualAnalysis | null>(null);
  const [newReqSkill, setNewReqSkill] = useState("");
  const [newReqImportance, setNewReqImportance] = useState<"required" | "optional">("required");
  const [updatingReqs, setUpdatingReqs] = useState(false);
  const included = useMemo(
    () =>
      skills
        .filter((skill) =>
          text.toLowerCase().includes(skill.name.toLowerCase()),
        )
        .slice(0, 12),
    [text],
  );
  const analyze = async () => {
    if (text.trim().length < 80) {
      setError(
        "Paste a job description with at least 80 characters to analyze.",
      );
      setResult(false);
      return;
    }
    setError("");
    setAnalyzing(true);
    setResult(false);
    setLiveAnalysis(null);
    try {
      if (apiMode === "live")
        setLiveAnalysis(
          await apiRequest<ManualAnalysis>("/jobs/manual", {
            method: "POST",
            body: JSON.stringify({
              description: text.trim(),
              title: roleTitle.trim() || undefined,
              company: companyName.trim() || undefined,
            }),
          }),
        );
      setResult(true);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Job analysis failed.",
      );
    } finally {
      setAnalyzing(false);
    }
  };
  const liveReqNames = (liveAnalysis?.required_skills ?? []).map((item) =>
    typeof item === "string" ? item : item.name,
  );
  const liveOptNames = [
    ...(liveAnalysis?.preferred_skills ?? []),
    ...(liveAnalysis?.optional_skills ?? []),
  ].map((item) => (typeof item === "string" ? item : item.name));

  const patchRequirements = async (nextReq: string[], nextOpt: string[]) => {
    const jid = liveAnalysis?.job_id ?? liveAnalysis?.id;
    if (!jid || apiMode !== "live") return;
    setUpdatingReqs(true);
    setError("");
    try {
      const updated = await apiRequest<ManualAnalysis>(
        `/jobs/${encodeURIComponent(jid)}/requirements`,
        {
          method: "PATCH",
          body: JSON.stringify({
            requirements: [
              ...nextReq.map((skill_name) => ({
                skill_name,
                importance: "required",
              })),
              ...nextOpt.map((skill_name) => ({
                skill_name,
                importance: "optional",
              })),
            ],
          }),
        },
      );
      setLiveAnalysis((prev) => ({ ...(prev ?? {}), ...updated }));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to update requirements.",
      );
    } finally {
      setUpdatingReqs(false);
    }
  };

  const addRequirement = () => {
    const clean = newReqSkill.trim();
    if (!clean) return;
    if (newReqImportance === "required") {
      if (!liveReqNames.includes(clean)) {
        void patchRequirements([...liveReqNames, clean], liveOptNames);
      }
    } else if (!liveOptNames.includes(clean)) {
      void patchRequirements(liveReqNames, [...liveOptNames, clean]);
    }
    setNewReqSkill("");
  };

  const removeRequirement = (name: string) => {
    void patchRequirements(
      liveReqNames.filter((item) => item !== name),
      liveOptNames.filter((item) => item !== name),
    );
  };

  const liveSkills = [...liveReqNames, ...liveOptNames];
  const displayedSkills =
    apiMode === "mock"
      ? included.length
        ? included.map((skill) => skill.name)
        : skills.slice(0, 4).map((skill) => skill.name)
      : liveSkills;
  const score = liveAnalysis?.compatibility ?? liveAnalysis?.match_score;
  return (
    <>
      <Header
        title="Bring a role. Decode the signal."
        eyebrow="MANUAL JD ANALYZER"
        description={
          apiMode === "mock"
            ? "Name-matching preview stays in the browser; no pasted text leaves mock mode."
            : "Submit a job description to extract structured requirements and compute deterministic 5-D compatibility."
        }
      />
      <div className="analyzer-grid">
        <GlassEffect className="analyzer-input">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">JOB DESCRIPTION INPUT</span>
              <h2>What does this role actually need?</h2>
            </div>
            <Label>{apiMode === "mock" ? "LOCAL MOCK" : "FASTAPI"}</Label>
          </div>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
              gap: "0.6rem",
              marginBottom: "0.75rem",
            }}
          >
            <input
              className="input"
              placeholder="Role title (optional)"
              value={roleTitle}
              onChange={(e) => setRoleTitle(e.target.value)}
            />
            <input
              className="input"
              placeholder="Company (optional)"
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
            />
          </div>
          <textarea
            aria-label="Paste a job description"
            value={text}
            onChange={(event) => {
              setText(event.target.value);
              setResult(false);
              setLiveAnalysis(null);
            }}
            placeholder="Paste or type a job description here. For example: a software engineering role requiring Python, SQL, cloud deployment and a track record of shipping products…"
          />
          <div className="analyzer-footer">
            <span>{text.trim().length} CHARACTERS · MINIMUM 80</span>
            <button
              className="btn btn-primary"
              type="button"
              onClick={() => void analyze()}
              disabled={analyzing}
            >
              <Sparkles size={14} />{" "}
              {analyzing ? "Analyzing…" : "Analyze description"}
            </button>
          </div>
          {error && (
            <p className="inline-error" role="alert">
              {error}
            </p>
          )}
        </GlassEffect>
        <GlassEffect className="analyzer-result">
          <span className="eyebrow">ANALYSIS RESULT</span>
          {result ? (
            <>
              <h2>
                {apiMode === "mock"
                  ? "Requirements mapped."
                  : liveAnalysis?.title ?? "Analysis returned."}
              </h2>
              {liveAnalysis?.confidence_warning && (
                <p className="inline-error" role="status">
                  {liveAnalysis.confidence_warning}
                </p>
              )}
              <p>
                {apiMode === "mock"
                  ? "In this prototype, skills are identified by direct name matches in the pasted text. Results are illustrative."
                  : (liveAnalysis?.explanation ??
                    "Structured requirements and compatibility computed by the FastAPI engine. Edit extracted requirements below if anything was missed.")}
              </p>
              <div className="analyzer-score">
                <strong>
                  {score === undefined || score === null
                    ? "—"
                    : `${Math.round(score)}%`}
                </strong>
                <span>
                  {apiMode === "mock"
                    ? "sample compatibility indicator"
                    : score === undefined || score === null
                      ? liveAnalysis?.status === "insufficient_candidate_evidence"
                        ? "insufficient candidate evidence — upload resume or confirm skills"
                        : "no compatibility score returned"
                      : `5-D compatibility${liveAnalysis?.partial ? " (partial)" : ""}`}
                </span>
              </div>
              {displayedSkills.length ? (
                <div className="skill-chips">
                  {displayedSkills.map((name) => (
                    <i key={name}>
                      {name}
                      {apiMode === "live" && liveAnalysis?.job_id && (
                        <button
                          type="button"
                          aria-label={`Remove requirement ${name}`}
                          disabled={updatingReqs}
                          style={{
                            marginLeft: "0.35rem",
                            background: "transparent",
                            border: "none",
                            color: "inherit",
                            cursor: "pointer",
                          }}
                          onClick={() => removeRequirement(name)}
                        >
                          ×
                        </button>
                      )}
                    </i>
                  ))}
                </div>
              ) : (
                <p>No required/preferred skill names were returned.</p>
              )}
              {apiMode === "live" && liveAnalysis?.job_id && (
                <div
                  style={{
                    display: "flex",
                    gap: "0.45rem",
                    flexWrap: "wrap",
                    marginTop: "0.75rem",
                  }}
                >
                  <input
                    className="input"
                    style={{ maxWidth: "200px" }}
                    placeholder="Add skill requirement…"
                    value={newReqSkill}
                    onChange={(e) => setNewReqSkill(e.target.value)}
                  />
                  <select
                    className="input"
                    style={{ maxWidth: "130px" }}
                    value={newReqImportance}
                    onChange={(e) =>
                      setNewReqImportance(
                        e.target.value === "optional" ? "optional" : "required",
                      )
                    }
                  >
                    <option value="required">Required</option>
                    <option value="optional">Optional</option>
                  </select>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    disabled={updatingReqs || !newReqSkill.trim()}
                    onClick={addRequirement}
                  >
                    {updatingReqs ? "Updating…" : "Update requirements"}
                  </button>
                </div>
              )}
              {(liveAnalysis?.tools_technologies?.length ||
                liveAnalysis?.education_requirements?.length ||
                liveAnalysis?.certification_requirements?.length ||
                liveAnalysis?.responsibilities?.length) && (
                <div className="text-secondary" style={{ display: "grid", gap: "0.45rem", marginTop: "0.75rem" }}>
                  {liveAnalysis.tools_technologies?.length ? (
                    <div>
                      <strong>Tools/Tech:</strong>{" "}
                      {liveAnalysis.tools_technologies.join(", ")}
                    </div>
                  ) : null}
                  {liveAnalysis.education_requirements?.length ? (
                    <div>
                      <strong>Education:</strong>{" "}
                      {liveAnalysis.education_requirements.join(" · ")}
                    </div>
                  ) : null}
                  {liveAnalysis.certification_requirements?.length ? (
                    <div>
                      <strong>Certifications:</strong>{" "}
                      {liveAnalysis.certification_requirements.join(", ")}
                    </div>
                  ) : null}
                  {liveAnalysis.responsibilities?.length ? (
                    <div>
                      <strong>Key responsibilities:</strong>
                      <ul style={{ paddingLeft: "1.1rem", marginTop: "0.25rem" }}>
                        {liveAnalysis.responsibilities.slice(0, 4).map((resp) => (
                          <li key={resp}>{resp}</li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </div>
              )}
              {apiMode === "mock" ? (
                <span className="reason-pill">
                  {included.length} explicit skill signals detected in pasted
                  text
                </span>
              ) : (
                <span className="reason-pill">
                  Matched {liveAnalysis?.matched_skills?.length ?? 0} · Partial{" "}
                  {liveAnalysis?.partial_skills?.length ?? 0} · Missing{" "}
                  {liveAnalysis?.missing_skills?.length ?? 0}
                </span>
              )}
              <Link className="text-link" href="/workspace">
                View multi-agent trace <ArrowRight size={14} />
              </Link>
            </>
          ) : (
            <EmptyState
              title="Awaiting a job description"
              detail="Paste at least 80 characters to preview a role analysis."
            />
          )}
        </GlassEffect>
      </div>
    </>
  );
}

function GapsScreen() {
  const [filter, setFilter] = useState("All");
  const [sort, setSort] = useState("gap");
  const [expanded, setExpanded] = useState<string | null>("SQL");
  const [hoveredSeverity, setHoveredSeverity] = useState<number | null>(null);
  const {
    data: gapData,
    isLoading,
    error,
  } = useSkilloraResource<SkillGapRecord[]>("gaps", "/gaps", skills);
  const sourceSkills = gapData ?? emptySkillGaps;
  const entries = useMemo(
    () =>
      sourceSkills
        .map((skill) => ({
          ...skill,
          gap: Math.max(0, skill.required - skill.level),
          status:
            skill.level >= skill.required
              ? "Matched"
              : skill.level === 0
                ? "Missing"
                : skill.level < skill.required - 20
                  ? "Critical"
                  : "Partial",
        }))
        .filter((skill) => filter === "All" || skill.status === filter)
        .sort((a, b) =>
          sort === "name"
            ? a.name.localeCompare(b.name)
            : sort === "level"
              ? a.level - b.level
              : b.gap - a.gap,
        ),
    [filter, sort, sourceSkills],
  );
  const severityData = useMemo(() => {
    const counts = ["Critical", "Partial", "Missing", "Matched"].map(
      (label) => ({
        label,
        count: sourceSkills.filter((skill) => {
          const status =
            skill.level >= skill.required
              ? "Matched"
              : skill.level === 0
                ? "Missing"
                : skill.level < skill.required - 20
                  ? "Critical"
                  : "Partial";
          return status === label;
        }).length,
      }),
    );
    return counts.map((item, index) => ({
      label: item.label,
      value: sourceSkills.length
        ? Math.round((item.count / sourceSkills.length) * 100)
        : 0,
      maxValue: 100,
      weight: sourceSkills.length
        ? Math.round((item.count / sourceSkills.length) * 100)
        : 0,
      color: ["#FF716D", "#F5B544", "#D0BCFF", "#00DFC1"][index],
    }));
  }, [sourceSkills]);
  if (apiMode === "live" && !gapData)
    return (
      <>
        <Header
          title="Find the gap behind the score."
          eyebrow="SKILL GAP MATRIX"
          description="The matrix is built from proficiency and requirement records returned by the API."
        />
        <GlassEffect
          className="live-resource-state"
          role={error ? "alert" : "status"}
        >
          <span className="eyebrow">
            {error ? "GAP MATRIX UNAVAILABLE" : "LOADING GAP MATRIX"}
          </span>
          <p>
            {error instanceof Error
              ? error.message
              : isLoading
                ? "Fetching gap evidence…"
                : "No gap data was returned."}
          </p>
        </GlassEffect>
      </>
    );
  const critical = sourceSkills.filter(
    (skill) =>
      skill.level < skill.required &&
      (skill.criticality === "Critical" || skill.required - skill.level > 20),
  ).length;
  const partial = sourceSkills.filter(
    (skill) => skill.level > 0 && skill.level < skill.required,
  ).length;
  const matched = sourceSkills.filter(
    (skill) => skill.level >= skill.required,
  ).length;
  return (
    <>
      <Header
        title="Find the gap behind the score."
        eyebrow="SKILL GAP MATRIX"
        description={`Proficiency vs. role target with status, priority, reason and evidence. ${apiMode === "mock" ? "Illustrative sample." : "API-returned data."}`}
        action={
          <Link className="btn btn-ghost" href="/simulator">
            Try what-if <ArrowRight size={14} />
          </Link>
        }
      />
      <div className="gap-summary">
        <Metric
          label="CRITICAL GAPS"
          value={critical}
          detail={
            apiMode === "mock"
              ? "Priority in sample role"
              : "Calculated from API response"
          }
          accent="red"
        />
        <Metric
          label="PARTIAL MATCH"
          value={partial}
          detail="Evidence needs strengthening"
          accent="amber"
        />
        <Metric
          label="MATCHED"
          value={matched}
          detail="At or above returned target"
          accent="teal"
        />
      </div>
      <GlassEffect className="gap-severity-card">
        <div className="panel-heading">
          <div>
            <span className="eyebrow">
              SEVERITY MIX ·{" "}
              {apiMode === "mock" ? "SAMPLE TAXONOMY" : "API DATA"}
            </span>
            <h2>Where evidence is most distant</h2>
          </div>
          <span className="illustrative-tag">{sourceSkills.length} skills</span>
        </div>
        <div className="gap-severity-body">
          <RingChart
            data={severityData}
            size={170}
            strokeWidth={7}
            ringGap={5}
            baseInnerRadius={18}
            hoveredIndex={hoveredSeverity}
            onHoverChange={setHoveredSeverity}
            defaultValue={100}
            defaultLabel="All skills"
          >
            {severityData.map((item, index) => (
              <Ring key={item.label} index={index} />
            ))}
            <RingCenter defaultLabel="All skills" />
          </RingChart>
          <RingLegend
            data={severityData}
            hoveredIndex={hoveredSeverity}
            onHoverChange={setHoveredSeverity}
          />
        </div>
        <p className="panel-caption">
          Status is derived from proficiency and role-target comparisons.
        </p>
      </GlassEffect>
      <GlassEffect className="gap-matrix-card">
        <div className="panel-heading">
          <div>
            <span className="eyebrow">SKILL EVIDENCE VS. ROLE TARGET</span>
            <h2>Expanded reasons; no mystery scores.</h2>
          </div>
          <div className="gap-controls">
            <label className="filter-wrap">
              <Filter size={13} />
              <select
                aria-label="Filter gaps by status"
                value={filter}
                onChange={(event) => setFilter(event.target.value)}
              >
                {["All", "Critical", "Partial", "Missing", "Matched"].map(
                  (item) => (
                    <option key={item}>{item}</option>
                  ),
                )}
              </select>
              <ChevronDown size={13} />
            </label>
            <label className="filter-wrap">
              <SlidersHorizontal size={13} />
              <select
                aria-label="Sort gaps"
                value={sort}
                onChange={(event) => setSort(event.target.value)}
              >
                <option value="gap">Largest gap</option>
                <option value="level">Lowest level</option>
                <option value="name">Skill name</option>
              </select>
              <ChevronDown size={13} />
            </label>
          </div>
        </div>
        <div className="gap-table-header">
          <span>SKILL · PRIORITY</span>
          <span>LEVEL / TARGET</span>
          <span>STATUS</span>
          <span>GAP</span>
          <span></span>
        </div>
        {entries.map((skill) => (
          <div className="expanded-gap" key={skill.name}>
            <button
              type="button"
              className="expanded-gap-head"
              aria-expanded={expanded === skill.name}
              onClick={() =>
                setExpanded(expanded === skill.name ? null : skill.name)
              }
            >
              <span className="expanded-name">
                <b>{skill.name}</b>
                <small>{skill.criticality} criticality</small>
              </span>
              <span className="comparison-meter">
                <i style={{ width: `${skill.level}%` }} />
                <b style={{ left: `${skill.required}%` }} />
                <small>
                  {skill.level} / {skill.required}
                </small>
              </span>
              <span className={`gap-state-chip ${skill.status.toLowerCase()}`}>
                {skill.status}
              </span>
              <strong className="gap-points">
                {skill.gap > 0 ? `−${skill.gap}` : "—"}
              </strong>
              <ChevronDown
                className={expanded === skill.name ? "rotate" : ""}
                size={14}
              />
            </button>
            {expanded === skill.name && (
              <div className="expanded-gap-detail">
                <p>
                  <b>WHY THIS GAP</b>{" "}
                  {skill.explanation ??
                    (skill.gap > 20
                      ? "Current evidence sits well below the role target."
                      : skill.gap > 0
                        ? "Proficiency is close to target; stronger evidence may help validate it."
                        : "Current proficiency meets the returned role requirement.")}
                </p>
                <span>
                  <b>EVIDENCE</b> {skill.evidence}
                </span>
                <span>
                  <b>REASON CODE</b>{" "}
                  {skill.reason_code ??
                    (skill.gap > 20
                      ? "HIGH_DEMAND + LOW_CONFIDENCE"
                      : skill.gap > 0
                        ? "PARTIAL_EVIDENCE"
                        : "TARGET_MET")}
                </span>
                <Link href="/simulator" className="text-link">
                  Simulate improvement <ArrowRight size={13} />
                </Link>
              </div>
            )}
          </div>
        ))}
        <div className="gap-legend">
          <span>
            <i className="legend-dot user" /> USER EVIDENCE LEVEL
          </span>
          <span>
            <i className="legend-marker" /> ROLE REQUIREMENT
          </span>
          <span>
            {apiMode === "mock"
              ? "ILLUSTRATIVE SAMPLE COMPARISON"
              : "API-RETURNED COMPARISON"}
          </span>
        </div>
      </GlassEffect>
    </>
  );
}

export function CoreScreen({ route }: Props) {
  const pieces = route.split("/").filter(Boolean);
  const root = pieces[0] ?? "dashboard";
  if (root === "dashboard") return <Dashboard />;
  if (root === "resume") return <ResumeScreen />;
  if (root === "profile") return <ProfileScreen />;
  if (root === "jobs")
    return (
      <JobsScreen
        detail={pieces.length === 2 && pieces[1] !== "compare"}
        compare={pieces[1] === "compare"}
        itemId={pieces[1]}
      />
    );
  if (root === "analyzer") return <Analyzer />;
  if (root === "gaps") return <GapsScreen />;
  return (
    <EmptyState
      title="Screen not available."
      detail="Return to the overview to choose another workspace route."
      action={
        <Link className="btn btn-ghost" href="/dashboard">
          Open dashboard
        </Link>
      }
    />
  );
}
