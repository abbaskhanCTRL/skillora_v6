"use client";

import { useEffect, useRef, useState } from "react";
import type { CSSProperties } from "react";
import Link from "next/link";
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  Clock,
  Play,
  RotateCcw,
  Sparkles,
  Target,
} from "lucide-react";
import {
  Ring,
  RingChart,
  RingCenter,
} from "@/components/charts/ring-chart";
import { GlassEffect } from "@/components/ui/glass-effect";
import {
  agentDescriptions,
  agentNames,
  jobs,
  overallReadiness,
  readiness,
  roadmap,
} from "@/lib/mock-data";
import {
  FeedbackWidget,
  Metric,
  MiniScore,
  PageHeading,
} from "@/components/app/screen-shared";
import { MarketScreen, ReportsScreen } from "@/components/app/screen-market-reports";
import {
  Phase6AgentCollaborationWidget,
  Phase6SimulatorTools,
} from "@/components/app/screen-phase6-widgets";
import { apiMode, apiRequest, cancelAgentRun } from "@/lib/api";

const quiz = [
  {
    prompt: "Which SQL clause filters rows before grouping?",
    options: ["HAVING", "WHERE", "ORDER BY", "LIMIT"],
    answer: 1,
    skill: "SQL",
  },
  {
    prompt: "What does a TypeScript interface primarily describe?",
    options: [
      "Runtime values",
      "A compile-time object shape",
      "A database index",
      "A DOM event",
    ],
    answer: 1,
    skill: "TypeScript",
  },
  {
    prompt:
      "Which HTTP method is typically idempotent for resource replacement?",
    options: ["POST", "PATCH", "PUT", "CONNECT"],
    answer: 2,
    skill: "REST APIs",
  },
  {
    prompt: "What is the main goal of a unit test?",
    options: [
      "Validate one unit of behavior",
      "Benchmark the whole system",
      "Replace integration tests",
      "Verify deployment networking",
    ],
    answer: 0,
    skill: "Testing",
  },
  {
    prompt: "Why do teams use container orchestration?",
    options: [
      "Write application types",
      "Schedule and manage containerized workloads",
      "Replace source control",
      "Design SQL schemas",
    ],
    answer: 1,
    skill: "Kubernetes",
  },
];

function WorkspaceScreen() {
  type LiveStatus = {
    type?: string;
    status?: string;
    progress?: number;
    agent_index?: number;
    current_agent?: string;
    agent?: string;
    agent_name?: string;
    error?: string;
    data?: {
      agent_name?: string;
      status?: string;
      progress_pct?: number;
      message?: string;
    };
  };
  const [status, setStatus] = useState<
    "idle" | "running" | "complete" | "failed"
  >("idle");
  const [step, setStep] = useState(-1);
  const [runId, setRunId] = useState(
    apiMode === "mock" ? "demo-run-741" : "—",
  );
  const [runTime, setRunTime] = useState("—");
  const [runError, setRunError] = useState("");
  const [connection, setConnection] = useState(
    apiMode === "mock" ? "MOCK" : "OFFLINE",
  );
  const [liveLogs, setLiveLogs] = useState<string[]>([]);
  const statusRef = useRef(status);
  const socketRef = useRef<WebSocket | null>(null);
  const pollTimerRef = useRef<number | null>(null);
  const pollingRef = useRef(false);
  const startPollingRef = useRef<(jobId: string) => void>(() => undefined);
  useEffect(() => {
    statusRef.current = status;
  }, [status]);
  useEffect(() => {
    if (apiMode !== "mock" || status !== "running") return;
    const timer = window.setTimeout(() => {
      if (step >= 9) {
        statusRef.current = "complete";
        setStatus("complete");
      } else setStep(step + 1);
    }, 1050);
    return () => window.clearTimeout(timer);
  }, [status, step]);
  useEffect(() => {
    if (apiMode === "mock") return;
    const storedJob = window.sessionStorage.getItem("skillora-active-run");
    if (storedJob) {
      setRunId(storedJob);
      setStep(0);
      statusRef.current = "running";
      setStatus("running");
      startPollingRef.current(storedJob);
    }
  }, []);
  useEffect(
    () => () => {
      if (socketRef.current) {
        socketRef.current.onclose = null;
        socketRef.current.close();
      }
      if (pollTimerRef.current !== null)
        window.clearTimeout(pollTimerRef.current);
    },
    [],
  );

  const stopLive = () => {
    pollingRef.current = false;
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    if (socketRef.current) {
      socketRef.current.onclose = null;
      socketRef.current.close();
      socketRef.current = null;
    }
  };
  const finishRun = (failed?: string) => {
    stopLive();
    window.sessionStorage.removeItem("skillora-active-run");
    if (failed) {
      setRunError(failed);
      statusRef.current = "failed";
      setStatus("failed");
      setConnection("OFFLINE");
    } else {
      statusRef.current = "complete";
      setStatus("complete");
      setStep(9);
      setConnection(apiMode === "mock" ? "MOCK" : "LIVE");
    }
  };
  const resolveAgentIndex = (rawName?: string) => {
    if (!rawName) return -1;
    const normalized = rawName
      .replace(/roadmapagent$/i, "Learning")
      .replace(/agent$/i, "")
      .trim()
      .toLowerCase();
    return agentNames.findIndex((name) => name.toLowerCase() === normalized);
  };
  const applyLiveStatus = (payload: LiveStatus) => {
    if (payload.type === "ping" || payload.type === "connected") return;
    const nested = payload.data && !Array.isArray(payload.data) ? payload.data : undefined;
    const state = (payload.status ?? nested?.status ?? "").toLowerCase();
    const agent =
      payload.current_agent ?? payload.agent ?? payload.agent_name ?? nested?.agent_name;
    const progressVal = payload.progress ?? nested?.progress_pct;
    if (agent)
      setLiveLogs((current) => {
        const line = `${new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })} [${agent.toUpperCase()}] ${state || "UPDATE"}`;
        return current
          .at(-1)
          ?.endsWith(`[${agent.toUpperCase()}] ${state || "UPDATE"}`)
          ? current
          : [...current.slice(-28), line];
      });
    const isTerminalRunFrame =
      payload.type === "done" ||
      (!payload.type &&
        (["completed", "complete", "partial", "succeeded", "done"].includes(state) ||
          Number(progressVal) >= 100));
    if (isTerminalRunFrame) {
      finishRun();
      return;
    }
    if (payload.type === "error" || ["failed", "error", "cancelled"].includes(state)) {
      finishRun(
        payload.error ||
          nested?.message ||
          "The backend analysis did not complete. Check the run log and retry.",
      );
      return;
    }
    const byName = resolveAgentIndex(agent);
    const fromProgress =
      Number.isFinite(Number(progressVal)) && Number(progressVal) > 0
        ? Math.min(9, Math.max(0, Math.ceil(Number(progressVal) / 10) - 1))
        : -1;
    const index = Number.isInteger(payload.agent_index)
      ? Math.max(0, Math.min(9, payload.agent_index!))
      : byName >= 0
        ? byName
        : fromProgress;
    if (index >= 0) setStep(index);
  };
  const startPolling = (jobId: string) => {
    if (pollingRef.current) return;
    pollingRef.current = true;
    setConnection("POLLING");
    const poll = async (attempt: number) => {
      if (!pollingRef.current || statusRef.current !== "running") return;
      try {
        const snapshot = await apiRequest<LiveStatus>(
          `/agents/status/${encodeURIComponent(jobId)}`,
        );
        applyLiveStatus(snapshot);
        if (!pollingRef.current || statusRef.current !== "running") return;
      } catch (error) {
        finishRun(
          error instanceof Error
            ? error.message
            : "Could not reach the agent status endpoint.",
        );
        return;
      }
      if (attempt >= 120) {
        finishRun("Status polling timed out. You can retry the analysis.");
        return;
      }
      pollTimerRef.current = window.setTimeout(
        () => void poll(attempt + 1),
        Math.min(5000, 1400 + attempt * 100),
      );
    };
    void poll(0);
  };
  startPollingRef.current = startPolling;

  const start = async () => {
    stopLive();
    setRunError("");
    setLiveLogs([]);
    setRunTime(
      new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    );
    if (apiMode === "mock") {
      const id = `demo-run-${Math.floor(100 + Math.random() * 899)}`;
      setRunId(id);
      setStep(0);
      statusRef.current = "running";
      setStatus("running");
      setConnection("MOCK");
      return;
    }
    setRunId("connecting…");
    setStep(0);
    statusRef.current = "running";
    setStatus("running");
    setConnection("CONNECTING");
    try {
      const response = await apiRequest<{ job_id: string; status: string }>(
        "/agents/run",
        {
          method: "POST",
          body: JSON.stringify({
            source: "workspace",
          }),
        },
      );
      if (!response.job_id)
        throw new Error("The backend did not return a job ID.");
      setRunId(response.job_id);
      window.sessionStorage.setItem("skillora-active-run", response.job_id);
      const wsBase = (
        process.env.NEXT_PUBLIC_WS_URL ?? "ws://localhost:8000"
      )
        .replace(/\/$/, "")
        .replace(/\/ws$/, "");
      try {
        const ticketRes = await apiRequest<{
          ticket?: string;
          data?: { ticket?: string };
        }>(`/agents/${encodeURIComponent(response.job_id)}/ws-ticket`, {
          method: "POST",
        });
        const ticket = ticketRes.data?.ticket ?? ticketRes.ticket;
        if (!ticket) {
          startPolling(response.job_id);
          return;
        }
        const socket = new WebSocket(
          `${wsBase}/ws/agents/${encodeURIComponent(response.job_id)}?ticket=${encodeURIComponent(ticket)}`,
        );
        socketRef.current = socket;
        socket.onopen = () => {
          if (statusRef.current === "running") setConnection("LIVE");
        };
        socket.onmessage = (event) => {
          try {
            applyLiveStatus(JSON.parse(String(event.data)) as LiveStatus);
          } catch {
            setLiveLogs((current) => [
              ...current.slice(-28),
              String(event.data).slice(0, 220),
            ]);
          }
        };
        socket.onerror = () => startPolling(response.job_id);
        socket.onclose = () => {
          if (statusRef.current === "running") startPolling(response.job_id);
        };
        window.setTimeout(() => {
          if (
            statusRef.current === "running" &&
            socket.readyState !== WebSocket.OPEN
          )
            startPolling(response.job_id);
        }, 3000);
      } catch {
        startPolling(response.job_id);
      }
    } catch (error) {
      finishRun(
        error instanceof Error
          ? error.message
          : "Could not start an analysis run.",
      );
    }
  };
  const currentProgress =
    status === "complete"
      ? 100
      : status === "idle" || status === "failed"
        ? 0
        : Math.round(
            ((Math.max(0, step) + (apiMode === "mock" ? 1 : 0)) /
              agentNames.length) *
              100,
          );
  const connectionDetail =
    apiMode === "mock"
      ? "Scripted local trace"
      : connection === "LIVE"
        ? "WebSocket event stream"
        : connection === "POLLING"
          ? "WebSocket unavailable · polling fallback"
          : connection === "CONNECTING"
            ? "Starting FastAPI agent run"
            : "Backend not connected";
  return (
    <>
      <PageHeading
        title="Ten specialists. One trace."
        eyebrow="MULTI-AGENT WORKSPACE"
        description={
          apiMode === "mock"
            ? "A deterministic local run walks through every analysis stage and exposes intermediate state."
            : "A FastAPI run streams agent events over WebSocket, with status polling as the fallback."
        }
        action={
          status === "running" ? (
            <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
              <span className="running-badge" role="status" aria-live="polite">
                <i /> RUNNING · {currentProgress}%
              </span>
              {apiMode === "live" && runId !== "—" && (
                <button
                  className="btn btn-ghost"
                  type="button"
                  aria-label="Cancel active multi-agent analysis"
                  onClick={() => void cancelAgentRun(runId).catch(() => undefined)}
                >
                  Cancel
                </button>
              )}
            </div>
          ) : (
            <button className="btn btn-primary" type="button" onClick={start}>
              <Play size={14} />{" "}
              {status === "complete" || status === "failed"
                ? "Run again"
                : "Start analysis"}
            </button>
          )
        }
      />
      <div className="workspace-summary">
        <Metric
          label="RUN ID"
          value={runId}
          detail={`Started ${runTime}`}
          accent="blue"
        />
        <Metric
          label="AGENTS COMPLETE"
          value={`${status === "complete" ? 10 : Math.max(0, step)}/10`}
          detail="Resume → Validation"
          accent="teal"
        />
        <Metric
          label="RUN STATUS"
          value={status.toUpperCase()}
          detail={
            status === "complete"
              ? "Analysis finished"
              : status === "running"
                ? "Waiting for agent updates"
                : status === "failed"
                  ? "Retry available"
                  : "Ready to start"
          }
          accent="purple"
        />
        <Metric
          label="LIVE CONNECTION"
          value={connection}
          detail={connectionDetail}
          accent="amber"
        />
      </div>
      {runError && (
        <p className="inline-error inline-status" role="alert">
          {runError}
        </p>
      )}
      <div className="workspace-grid">
        <GlassEffect className="agent-trace-card">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">PIPELINE PROGRESS</span>
              <h2>Analysis trace</h2>
            </div>
            <span className="run-code">{runId}</span>
          </div>
          <div className="workspace-progress">
            <i style={{ width: `${currentProgress}%` }} />
            <span>{currentProgress}%</span>
          </div>
          <div className="agent-rows" aria-live="polite">
            {agentNames.map((name, index) => {
              const agentState =
                status === "complete" || (status === "running" && index < step)
                  ? "complete"
                  : status === "running" && index === step
                    ? "running"
                    : status === "failed" && index === step
                      ? "failed"
                      : "pending";
              return (
                <div className={`agent-row ${agentState}`} key={name}>
                  <span className="agent-row-index">
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <span className="agent-state-indicator">
                    {agentState === "complete" ? (
                      <Check size={13} />
                    ) : agentState === "running" ? (
                      <i />
                    ) : agentState === "failed" ? (
                      "!"
                    ) : (
                      ""
                    )}
                  </span>
                  <div>
                    <strong>{name} agent</strong>
                    <p>{agentDescriptions[index]}</p>
                  </div>
                  <span className="agent-state-label">
                    {agentState === "complete"
                      ? "COMPLETE"
                      : agentState === "running"
                        ? "RUNNING"
                        : agentState === "failed"
                          ? "FAILED"
                          : "PENDING"}
                  </span>
                  {agentState === "complete" && apiMode === "mock" && (
                    <span className="agent-duration">1.0s</span>
                  )}
                </div>
              );
            })}
          </div>
          <div className="trace-footer">
            <span>
              <Clock size={13} />
              {status === "complete"
                ? apiMode === "mock"
                  ? "10.2s · illustrative duration"
                  : "Backend analysis completed"
                : status === "running"
                  ? "Live run progress"
                  : "No analysis run is active"}
            </span>
            {status === "complete" && (
              <Link className="text-link" href="/reports">
                Open report <ArrowRight size={13} />
              </Link>
            )}
          </div>
        </GlassEffect>
        <div className="workspace-aside">
          <GlassEffect className="terminal-card">
            <div className="terminal-heading">
              <span>
                <i />
                <i />
                <i />
              </span>{" "}
              RUN LOG · {runId}
            </div>
            <div className="terminal-body" aria-live="polite">
              {apiMode === "mock" ? (
                <>
                  <p>
                    <i>{runTime === "—" ? "READY" : runTime}</i>{" "}
                    <span>Pipeline initialized in mock mode.</span>
                  </p>
                  {agentNames
                    .slice(
                      0,
                      Math.max(0, step + (status === "complete" ? 1 : 0)),
                    )
                    .map((name, index) => (
                      <p key={name}>
                        <i>{String(index + 1).padStart(2, "0")}</i>{" "}
                        <span>
                          [{name.toUpperCase()}] {agentDescriptions[index]}
                        </span>
                      </p>
                    ))}
                  {status === "running" && (
                    <p className="terminal-current">
                      <i>NOW</i>{" "}
                      <span>Processing sample stage {step + 1}/10…</span>
                    </p>
                  )}
                  {status === "complete" && (
                    <p className="terminal-success">
                      <i>DONE</i>{" "}
                      <span>Validation passed · sample result ready.</span>
                    </p>
                  )}
                </>
              ) : liveLogs.length ? (
                liveLogs.map((entry, index) => (
                  <p key={`${index}-${entry}`}>
                    <i>{String(index + 1).padStart(2, "0")}</i>
                    <span>{entry}</span>
                  </p>
                ))
              ) : (
                <p>
                  <i>READY</i>
                  <span>Start an analysis to receive backend events.</span>
                </p>
              )}
            </div>
            <div className="terminal-foot">
              {apiMode === "mock"
                ? `MOCK WORKER: ${status.toUpperCase()}`
                : `LIVE WORKER: ${status.toUpperCase()} · ${connection}`}
            </div>
          </GlassEffect>
          <GlassEffect className="workspace-note">
            <span className="eyebrow">LATE JOIN REPLAY</span>
            <p>
              {apiMode === "mock"
                ? "This scripted trace can be replayed locally without requiring a server event stream."
                : "The active job ID is kept for this tab; after a reload, the workspace reattaches through status polling."}
            </p>
            <button className="text-link" type="button" onClick={start}>
              <RotateCcw size={13} />{" "}
              {apiMode === "mock" ? "Replay sample run" : "Start a new run"}
            </button>
          </GlassEffect>
          <GlassEffect className="workspace-note">
            <span className="eyebrow">LIVE BACKEND</span>
            <p>
              {apiMode === "mock"
                ? "Switch mock mode off and set the FastAPI and WebSocket URLs to activate live agent progress."
                : "WebSocket updates fall back to the authenticated status endpoint when unavailable."}
            </p>
          </GlassEffect>
          <Phase6AgentCollaborationWidget runId={runId} status={status} />
        </div>
      </div>
    </>
  );
}
type RoleRecommendation = {
  id: string;
  job_id?: string;
  title: string;
  company?: string;
  location?: string;
  remote?: boolean;
  source?: string;
  data_provenance?: string;
  transition_category?: string;
  transition_label?: string;
  matches_target_role?: boolean;
  match?: number;
  match_score?: number;
  compatibility?: number;
  partial?: boolean;
  dimensions?: Record<string, number | null>;
  transferable_skills?: string[];
  partial_skills?: string[];
  missing_skills?: string[];
  prerequisite_bridge?: Array<{
    target_skill: string;
    prerequisites: string[];
    unmet_prerequisites: string[];
  }>;
  rationale?: string;
  salary?: string;
  salary_band?: string;
  trend?: string | null;
  demand_trend?: string | null;
  skills?: string[];
};

type TransitionsPayload = {
  status: string;
  candidate_has_evidence: boolean;
  target_role?: string | null;
  message?: string;
  recommendations: RoleRecommendation[];
};

function RoleMatcher() {
  const [transitions, setTransitions] = useState<TransitionsPayload | null>(null);
  const [loading, setLoading] = useState(apiMode === "live");
  const [errorMsg, setErrorMsg] = useState("");
  const [filterCat, setFilterCat] = useState("all");

  useEffect(() => {
    if (apiMode !== "live") return;
    let active = true;
    setLoading(true);
    apiRequest<TransitionsPayload>("/recommendations/transitions")
      .then((res) => {
        if (active) setTransitions(res);
      })
      .catch((err) => {
        if (active)
          setErrorMsg(
            err instanceof Error
              ? err.message
              : "Failed to load role transition recommendations.",
          );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (apiMode === "live" && loading) {
    return (
      <>
        <PageHeading
          title="Fit is a set of signals."
          eyebrow="CAREER TRANSITION EXPLORER"
          description="Evaluating close matches, adjacent transitions and prerequisite bridges against your real skills."
        />
        <GlassEffect className="live-resource-state" role="status">
          <span className="eyebrow">LOADING TRANSITIONS</span>
          <p>Scoring role transitions via deterministic 5-D engine…</p>
        </GlassEffect>
      </>
    );
  }

  if (apiMode === "live" && errorMsg && !transitions) {
    return (
      <>
        <PageHeading
          title="Fit is a set of signals."
          eyebrow="CAREER TRANSITION EXPLORER"
          description="Ranked role and career transition explorer."
        />
        <GlassEffect className="live-resource-state" role="alert">
          <span className="eyebrow">TRANSITIONS UNAVAILABLE</span>
          <p>{errorMsg}</p>
        </GlassEffect>
      </>
    );
  }

  if (
    apiMode === "live" &&
    transitions &&
    (!transitions.candidate_has_evidence || !transitions.recommendations.length)
  ) {
    return (
      <>
        <PageHeading
          title="Fit is a set of signals."
          eyebrow="CAREER TRANSITION EXPLORER"
          description="Career transitions require candidate skill evidence before ranking."
        />
        <GlassEffect className="live-resource-state">
          <span className="eyebrow">INSUFFICIENT EVIDENCE</span>
          <p>
            {transitions.message ??
              "Upload a resume or add confirmed skills in your profile to unlock deterministic transition paths."}
          </p>
          <Link className="btn btn-primary" href="/profile">
            Update profile & skills <ArrowRight size={14} />
          </Link>
        </GlassEffect>
      </>
    );
  }

  const rawItems: RoleRecommendation[] =
    apiMode === "mock"
      ? jobs
      : transitions?.recommendations ?? [];

  const visibleItems =
    filterCat === "all"
      ? rawItems
      : rawItems.filter((item) => item.transition_category === filterCat);

  return (
    <>
      <PageHeading
        title="Fit is a set of signals."
        eyebrow="CAREER TRANSITION EXPLORER"
        description={
          apiMode === "mock"
            ? "Sample roles ranked against illustrative readiness; not a hiring prediction."
            : `Real 5-D compatibility across close matches, adjacent moves and stretch transitions${transitions?.target_role ? ` (target: ${transitions.target_role})` : ""}.`
        }
      />

      {apiMode === "live" && (
        <div
          style={{
            display: "flex",
            gap: "0.5rem",
            flexWrap: "wrap",
            marginBottom: "1rem",
          }}
        >
          {[
            ["all", "All paths"],
            ["close_match", "Close Match"],
            ["adjacent_transition", "Adjacent Transition"],
            ["stretch_transition", "Stretch Transition"],
          ].map(([key, label]) => (
            <button
              key={key}
              type="button"
              className={`chip ${filterCat === key ? "active" : ""}`}
              onClick={() => setFilterCat(key)}
            >
              {label}
            </button>
          ))}
        </div>
      )}

      {visibleItems.length ? (
        <div className="role-list">
          {visibleItems.map((entry, index) => {
            const fit = Math.round(
              entry.compatibility ?? entry.match ?? entry.match_score ?? 0,
            );
            const skillsList = entry.skills ?? [];
            return (
              <GlassEffect className="role-match-card" key={entry.id}>
                <span className="role-rank">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <div className="role-info">
                  <Link href={`/jobs/${entry.job_id ?? entry.id}`}>
                    <h2>
                      {entry.title} <ArrowUpRight size={14} />
                    </h2>
                  </Link>
                  <p>
                    {entry.company ?? "Role template"} ·{" "}
                    {entry.location ?? "Flexible"}
                    {entry.transition_label ? ` · ${entry.transition_label}` : ""}
                    {entry.data_provenance === "curated_role_definition"
                      ? " · Curated role template"
                      : ""}
                  </p>
                  {entry.transferable_skills?.length ? (
                    <div className="skill-chips">
                      {entry.transferable_skills.slice(0, 5).map((s) => (
                        <i key={`tr-${s}`}>Transferable: {s}</i>
                      ))}
                      {(entry.missing_skills ?? []).slice(0, 4).map((s) => (
                        <i key={`gap-${s}`}>Gap: {s}</i>
                      ))}
                    </div>
                  ) : (
                    <div className="skill-chips">
                      {skillsList.map((skill) => (
                        <i key={skill}>{skill}</i>
                      ))}
                    </div>
                  )}
                  <small className="role-reason">
                    {entry.rationale ??
                      (apiMode === "mock"
                        ? `Sample role signals: ${skillsList.slice(0, 2).join(", ")}`
                        : "Computed by deterministic 5-D ScoringEngine.")}
                  </small>
                  {entry.prerequisite_bridge?.length ? (
                    <small style={{ display: "block", marginTop: "0.3rem", opacity: 0.8 }}>
                      Bridge prerequisites:{" "}
                      {entry.prerequisite_bridge
                        .slice(0, 2)
                        .map((b) =>
                          b.unmet_prerequisites.length
                            ? `${b.target_skill} <- ${b.unmet_prerequisites.join(", ")}`
                            : `${b.target_skill} (prereqs met)`,
                        )
                        .join(" · ")}
                    </small>
                  ) : null}
                </div>
                <div className="role-match-meter">
                  <MiniScore value={fit} />
                  <strong>{fit}%</strong>
                  <span>
                    {apiMode === "mock"
                      ? "SAMPLE FIT"
                      : entry.partial
                        ? "5-D FIT (PARTIAL)"
                        : "5-D FIT"}
                  </span>
                  <i>
                    <b style={{ width: `${fit}%` }} />
                  </i>
                </div>
                <div className="role-trend">
                  <span>
                    {entry.salary ?? entry.salary_band ?? "Salary not disclosed"}
                  </span>
                  <small>
                    {entry.matches_target_role
                      ? "Matches target role"
                      : entry.trend ?? entry.demand_trend ?? "5-D evaluated"}
                  </small>
                </div>
                <Link
                  className="role-arrow"
                  aria-label={`View ${entry.title}`}
                  href={`/jobs/${entry.job_id ?? entry.id}`}
                >
                  <ArrowRight size={16} />
                </Link>
              </GlassEffect>
            );
          })}
        </div>
      ) : (
        <GlassEffect className="live-resource-state">
          <span className="eyebrow">NO TRANSITIONS IN FILTER</span>
          <p>Switch transition category filter or explore open jobs.</p>
        </GlassEffect>
      )}
      <FeedbackWidget
        targetType="recommendation"
        label="Rate career transition recommendations"
      />
    </>
  );
}

type SavedAnalysisSummary = {
  id: string;
  job_title: string;
  company?: string;
  readiness_raw?: number | null;
  partial?: boolean;
  gaps?: Array<{
    skill_name: string;
    status: string;
    importance: string;
    user_proficiency: number;
    required_level: number;
  }>;
};

type SavedScenario = {
  id: string;
  name: string;
  baseline_readiness?: number | null;
  simulated_readiness?: number | null;
  delta?: number | null;
  assumptions?: string[];
  created_at?: string | null;
};

type SimulationResult = {
  current_readiness?: number | null;
  simulated_readiness?: number | null;
  overall_readiness?: number | null;
  score?: number | null;
  delta?: number | null;
  per_dimension_deltas?: Record<string, number | null>;
  affected_skills?: string[];
  acquired_skills?: string[];
  newly_covered_requirements?: string[];
  remaining_gaps?: string[];
  assumptions?: string[];
  unavailable_dimensions?: string[];
  highest_impact_skill?: string;
  dimensions?: Array<{
    label: string;
    short?: string;
    value: number;
    weight?: number;
    color?: string;
  }>;
};

function Simulator() {
  const [analyses, setAnalyses] = useState<SavedAnalysisSummary[]>([]);
  const [selectedAnalysisId, setSelectedAnalysisId] = useState("");
  const [loadingAnalyses, setLoadingAnalyses] = useState(apiMode === "live");
  const [overrides, setOverrides] = useState<Record<string, number>>(() =>
    apiMode === "mock" ? { SQL: 48, TypeScript: 66 } : ({} as Record<string, number>),
  );
  const [acquiredSkills, setAcquiredSkills] = useState<string[]>([]);
  const [customSkillInput, setCustomSkillInput] = useState("");
  const [liveResult, setLiveResult] = useState<SimulationResult | null>(null);
  const [savedScenarios, setSavedScenarios] = useState<SavedScenario[]>([]);
  const [scenarioName, setScenarioName] = useState("");
  const [savingScenario, setSavingScenario] = useState(false);
  const [liveError, setLiveError] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [simulating, setSimulating] = useState(false);

  const selectedAnalysis = analyses.find((a) => a.id === selectedAnalysisId);

  useEffect(() => {
    if (apiMode !== "live") return;
    let active = true;
    setLoadingAnalyses(true);
    apiRequest<SavedAnalysisSummary[]>("/analyses/list")
      .then((rows) => {
        if (!active) return;
        setAnalyses(rows);
        if (rows[0]) {
          setSelectedAnalysisId(rows[0].id);
          const initMap: Record<string, number> = {};
          for (const g of (rows[0].gaps ?? []).slice(0, 6)) {
            initMap[g.skill_name] = Math.round(
              g.user_proficiency <= 1 ? g.user_proficiency * 100 : g.user_proficiency,
            );
          }
          setOverrides(initMap);
        }
      })
      .catch((err) => {
        if (active)
          setLiveError(
            err instanceof Error ? err.message : "Failed to load saved analyses.",
          );
      })
      .finally(() => {
        if (active) setLoadingAnalyses(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (apiMode !== "live" || !selectedAnalysisId) return;
    let active = true;
    apiRequest<SavedScenario[]>(
      `/analyses/${encodeURIComponent(selectedAnalysisId)}/scenarios`,
    )
      .then((rows) => {
        if (active) setSavedScenarios(rows);
      })
      .catch(() => {
        /* ignore scenarios load errors */
      });
    return () => {
      active = false;
    };
  }, [selectedAnalysisId]);

  const debounceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const latestReqSeqRef = useRef<number>(0);

  const runLiveSimulation = async (
    nextOverrides = overrides,
    nextAcquired = acquiredSkills,
  ) => {
    if (apiMode !== "live" || !selectedAnalysisId) return;
    setSimulating(true);
    setLiveError("");
    setStatusMsg("");
    try {
      const res = await apiRequest<any>(
        `/analyses/${encodeURIComponent(selectedAnalysisId)}/simulate`,
        {
          method: "POST",
          body: JSON.stringify({
            proficiencies: nextOverrides,
            acquired_skills: nextAcquired,
          }),
        },
      );
      const data = res?.data ?? res;
      setLiveResult(data);
    } catch (err) {
      setLiveError(
        err instanceof Error ? err.message : "What-if simulation failed.",
      );
    } finally {
      setSimulating(false);
    }
  };

  const handleSliderChange = (skillName: string, value: number) => {
    const nextOverrides = {
      ...overrides,
      [skillName]: value,
    };
    setOverrides(nextOverrides);

    if (apiMode === "live" && selectedAnalysisId) {
      if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
      debounceTimerRef.current = setTimeout(() => {
        const seq = ++latestReqSeqRef.current;
        setSimulating(true);
        setLiveError("");
        apiRequest<any>(
          `/analyses/${encodeURIComponent(selectedAnalysisId)}/simulate`,
          {
            method: "POST",
            body: JSON.stringify({
              proficiencies: nextOverrides,
              acquired_skills: acquiredSkills,
            }),
          },
        )
          .then((res) => {
            if (seq === latestReqSeqRef.current) {
              const data = res?.data ?? res;
              setLiveResult(data);
            }
          })
          .catch((err) => {
            if (seq === latestReqSeqRef.current) {
              setLiveError(
                err instanceof Error ? err.message : "Live recalculation failed.",
              );
            }
          })
          .finally(() => {
            if (seq === latestReqSeqRef.current) {
              setSimulating(false);
            }
          });
      }, 300);
    }
  };

  const handleReset = () => {
    setOverrides({});
    setAcquiredSkills([]);
    setLiveResult(null);
    if (apiMode === "live" && selectedAnalysisId) {
      void runLiveSimulation({}, []);
    }
  };

  const toggleAcquired = (skillName: string) => {
    const exists = acquiredSkills.includes(skillName);
    const next = exists
      ? acquiredSkills.filter((s) => s !== skillName)
      : [...acquiredSkills, skillName];
    setAcquiredSkills(next);
    if (apiMode === "live") void runLiveSimulation(overrides, next);
  };

  const addCustomHypothetical = () => {
    const clean = customSkillInput.trim();
    if (!clean) return;
    if (!acquiredSkills.includes(clean)) {
      const next = [...acquiredSkills, clean];
      setAcquiredSkills(next);
      setCustomSkillInput("");
      if (apiMode === "live") void runLiveSimulation(overrides, next);
    }
  };

  const handleSaveScenario = async () => {
    if (apiMode !== "live" || !selectedAnalysisId || !liveResult) return;
    setSavingScenario(true);
    setLiveError("");
    setStatusMsg("");
    try {
      const saved = await apiRequest<SavedScenario>(
        `/analyses/${encodeURIComponent(selectedAnalysisId)}/scenarios`,
        {
          method: "POST",
          body: JSON.stringify({
            name:
              scenarioName.trim() ||
              `Scenario (+${acquiredSkills.slice(0, 2).join(", ") || "proficiency"})`,
            overrides: Object.entries(overrides).map(([skill_name, proficiency]) => ({
              skill_name,
              proficiency,
            })),
            acquired_skills: acquiredSkills,
            baseline_readiness: liveResult.current_readiness,
            simulated_readiness: liveResult.simulated_readiness,
            delta: liveResult.delta,
            dimensions_snapshot: liveResult.dimensions ?? [],
            assumptions: liveResult.assumptions ?? [],
          }),
        },
      );
      setSavedScenarios((prev) => [saved, ...prev]);
      setScenarioName("");
      setStatusMsg(`Saved scenario "${saved.name}" to PostgreSQL.`);
    } catch (err) {
      setLiveError(
        err instanceof Error ? err.message : "Could not save scenario.",
      );
    } finally {
      setSavingScenario(false);
    }
  };

  const mockSql = overrides.SQL ?? 48;
  const mockTs = overrides.TypeScript ?? 66;
  const localScore = Math.round(
    Math.min(
      94,
      overallReadiness + (mockSql - 48) * 0.22 + (mockTs - 66) * 0.14,
    ),
  );
  const baselineScore =
    apiMode === "mock"
      ? overallReadiness
      : (liveResult?.current_readiness ?? selectedAnalysis?.readiness_raw ?? undefined);
  const current =
    apiMode === "mock"
      ? localScore
      : (liveResult?.simulated_readiness ??
        liveResult?.overall_readiness ??
        liveResult?.score ??
        undefined);
  const dimensions = (
    apiMode === "mock"
      ? readiness
      : (liveResult?.dimensions ??
        readiness.map((item) => ({ ...item, value: 0 })))
  ).map((item, index) => ({
    ...item,
    value:
      apiMode === "mock"
        ? index === 0
          ? Math.min(98, item.value + Math.round((mockSql - 48) * 0.25))
          : index === 1
            ? Math.min(98, item.value + Math.round((mockSql - 48) * 0.24))
            : item.value
        : (liveResult?.dimensions?.[index]?.value ?? 0),
    maxValue: 100,
  }));

  if (apiMode === "live" && loadingAnalyses) {
    return (
      <>
        <PageHeading
          title="Change one input. See the scenario."
          eyebrow="WHAT-IF SIMULATOR"
          description="Loading your saved analyses for hypothetical skill modeling…"
        />
        <GlassEffect className="live-resource-state" role="status">
          <span className="eyebrow">LOADING ANALYSES</span>
          <p>Fetching persisted compatibility snapshots…</p>
        </GlassEffect>
      </>
    );
  }

  if (apiMode === "live" && !analyses.length) {
    return (
      <>
        <PageHeading
          title="Change one input. See the scenario."
          eyebrow="WHAT-IF SIMULATOR"
          description="Run an analysis first to simulate hypothetical skill acquisition."
        />
        <GlassEffect className="live-resource-state">
          <span className="eyebrow">NO SAVED ANALYSES</span>
          <p>Analyze a job description or run the workspace pipeline first.</p>
          <Link className="btn btn-primary" href="/analyzer">
            Analyze a job description <ArrowRight size={14} />
          </Link>
        </GlassEffect>
      </>
    );
  }

  const sliderSkills =
    apiMode === "mock"
      ? [
          { name: "SQL", target: 82 },
          { name: "TypeScript", target: 76 },
        ]
      : (selectedAnalysis?.gaps ?? []).slice(0, 6).map((g) => ({
          name: g.skill_name,
          target: Math.round(
            g.required_level <= 1 ? g.required_level * 100 : g.required_level,
          ),
          status: g.status,
        }));

  const missingCandidates =
    apiMode === "live"
      ? (selectedAnalysis?.gaps ?? [])
          .filter((g) => ["MISSING", "CRITICAL", "PARTIAL"].includes(g.status))
          .map((g) => g.skill_name)
      : ["Docker", "Kubernetes", "PostgreSQL"];

  return (
    <>
      <PageHeading
        title="Change one input. See the scenario."
        eyebrow="WHAT-IF SIMULATOR"
        description="Simulate hypothetical skill acquisition and proficiency changes in-memory without altering saved resume records."
      />
      <div className="simulator-layout">
        <GlassEffect className="sim-controls">
          <span className="eyebrow">HYPOTHETICAL INPUTS</span>
          <h2>Choose skills & target analysis.</h2>

          {apiMode === "live" && (
            <label style={{ display: "grid", gap: "0.3rem", marginBottom: "0.85rem" }}>
              <span className="eyebrow">TARGET SAVED ANALYSIS</span>
              <select
                className="input"
                value={selectedAnalysisId}
                onChange={(e) => {
                  const id = e.target.value;
                  setSelectedAnalysisId(id);
                  setLiveResult(null);
                  setAcquiredSkills([]);
                  const picked = analyses.find((a) => a.id === id);
                  const nextMap: Record<string, number> = {};
                  for (const g of (picked?.gaps ?? []).slice(0, 6)) {
                    nextMap[g.skill_name] = Math.round(
                      g.user_proficiency <= 1
                        ? g.user_proficiency * 100
                        : g.user_proficiency,
                    );
                  }
                  setOverrides(nextMap);
                }}
              >
                {analyses.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.job_title}
                    {a.company ? ` · ${a.company}` : ""} (
                    {a.readiness_raw !== null && a.readiness_raw !== undefined
                      ? `${Math.round(a.readiness_raw)}%`
                      : "Partial"}
                    )
                  </option>
                ))}
              </select>
            </label>
          )}

          {sliderSkills.map((skill) => {
            const val = overrides[skill.name] ?? 50;
            return (
              <div className="sim-skill" key={skill.name}>
                <div>
                  <label htmlFor={`sim-${skill.name}`}>{skill.name}</label>
                  <strong>
                    {val}
                    <small>/100</small>
                  </strong>
                </div>
                <input
                  id={`sim-${skill.name}`}
                  type="range"
                  min="0"
                  max="100"
                  value={val}
                  onChange={(event) => {
                    handleSliderChange(skill.name, Number(event.target.value));
                  }}
                  style={{ "--skill-level": `${val}%` } as CSSProperties}
                />
                <small>Role target {skill.target}</small>
              </div>
            );
          })}

          <div style={{ marginTop: "0.9rem" }}>
            <span className="eyebrow">ACQUIRE HYPOTHETICAL SKILLS</span>
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "0.4rem",
                marginTop: "0.45rem",
              }}
            >
              {missingCandidates.map((skillName) => (
                <button
                  key={skillName}
                  type="button"
                  className={`chip ${acquiredSkills.includes(skillName) ? "active" : ""}`}
                  onClick={() => toggleAcquired(skillName)}
                >
                  {acquiredSkills.includes(skillName) ? "✓ " : "+ "}
                  {skillName}
                </button>
              ))}
            </div>
            <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.55rem" }}>
              <input
                className="input"
                placeholder="Add another hypothetical skill…"
                value={customSkillInput}
                onChange={(e) => setCustomSkillInput(e.target.value)}
              />
              <button
                type="button"
                className="btn btn-ghost"
                onClick={addCustomHypothetical}
              >
                Add
              </button>
            </div>
          </div>

          {apiMode === "live" && (
            <div style={{ marginTop: "0.9rem", display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
              <button
                type="button"
                className="btn btn-primary"
                disabled={simulating}
                onClick={() => void runLiveSimulation()}
              >
                <Sparkles size={14} />{" "}
                {simulating ? "Recalculating…" : "Recalculate now"}
              </button>
              <button
                type="button"
                className="btn btn-ghost"
                disabled={simulating || (Object.keys(overrides).length === 0 && acquiredSkills.length === 0)}
                onClick={handleReset}
              >
                Reset to baseline
              </button>
            </div>
          )}

          {statusMsg && (
            <p className="inline-status" role="status">
              {statusMsg}
            </p>
          )}
          {liveError && (
            <p className="inline-error" role="alert">
              {liveError}
            </p>
          )}
        </GlassEffect>

        <GlassEffect className="sim-result">
          <span className="eyebrow">
            {simulating ? "COMPUTING SCENARIO…" : "HYPOTHETICAL SCENARIO"}
          </span>
          <h2>Your scenario</h2>
          <div className="sim-ring-wrap">
            <RingChart
              data={dimensions}
              size={250}
              strokeWidth={10}
              ringGap={6}
              baseInnerRadius={44}
              defaultValue={current ?? baselineScore ?? 0}
            >
              {dimensions.map((item, index) => (
                <Ring key={item.label} index={index} />
              ))}
              <RingCenter />
            </RingChart>
          </div>
          <div className="sim-delta">
            <span>
              BASELINE{" "}
              <b>
                {baselineScore !== undefined && baselineScore !== null
                  ? `${Math.round(baselineScore)}%`
                  : "—"}
              </b>
            </span>
            <span>
              SCENARIO{" "}
              <b>
                {current !== undefined && current !== null
                  ? `${Math.round(current)}%`
                  : "—"}
              </b>
            </span>
            <strong>
              {liveResult?.delta !== undefined && liveResult?.delta !== null ? (
                <>
                  {Number(liveResult.delta) >= 0 ? "+" : ""}
                  {(Number(liveResult.delta) || 0).toFixed(1)} <small>PTS</small>
                </>
              ) : apiMode === "mock" && baselineScore !== undefined && current !== undefined ? (
                <>
                  {current >= baselineScore ? "+" : ""}
                  {Math.round(current - baselineScore)} <small>PTS</small>
                </>
              ) : (
                "—"
              )}
            </strong>
          </div>

          {liveResult?.per_dimension_deltas && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: "0.35rem", margin: "0.65rem 0" }}>
              {Object.entries(liveResult.per_dimension_deltas).map(([k, v]) => (
                <span className="chip" key={k}>
                  {k.replaceAll("_", " ")}:{" "}
                  {v === null ? "N/A" : `${Number(v) >= 0 ? "+" : ""}${(Number(v) || 0).toFixed(1)}`}
                </span>
              ))}
            </div>
          )}

          {liveResult?.newly_covered_requirements?.length ? (
            <p className="text-secondary">
              <strong>Newly covered:</strong>{" "}
              {liveResult.newly_covered_requirements.join(", ")}
            </p>
          ) : null}
          {liveResult?.remaining_gaps?.length ? (
            <p className="text-secondary opacity-85">
              <strong>Remaining gaps:</strong>{" "}
              {liveResult.remaining_gaps.slice(0, 6).join(", ")}
            </p>
          ) : null}

          <div className="sim-insight">
            <span className="eyebrow">LARGEST CURRENT LEVER</span>
            <strong>
              {apiMode === "mock"
                ? mockSql - 48 > (mockTs - 66) * 0.64
                  ? "SQL"
                  : "TypeScript"
                : liveResult?.highest_impact_skill ?? "Run simulation to see lever"}
            </strong>
            <p>
              {liveResult?.assumptions?.[0] ??
                "Hypothetical scenario only—does not mutate verified resume skill records."}
            </p>
          </div>

          {apiMode === "live" && liveResult && (
            <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.75rem" }}>
              <input
                className="input"
                placeholder="Name this scenario…"
                value={scenarioName}
                onChange={(e) => setScenarioName(e.target.value)}
              />
              <button
                type="button"
                className="btn btn-ghost"
                disabled={savingScenario}
                onClick={() => void handleSaveScenario()}
              >
                {savingScenario ? "Saving…" : "Save scenario"}
              </button>
            </div>
          )}

          {savedScenarios.length > 0 && (
            <div style={{ marginTop: "0.85rem" }}>
              <span className="eyebrow">SAVED SCENARIOS</span>
              <ul className="text-secondary pl-4 mt-1">
                {savedScenarios.slice(0, 5).map((sc) => (
                  <li key={sc.id}>
                    <strong>{sc.name}</strong>:{" "}
                    {sc.baseline_readiness ?? "—"}% → {sc.simulated_readiness ?? "—"}% (
                    {sc.delta !== null && sc.delta !== undefined
                      ? `${Number(sc.delta) >= 0 ? "+" : ""}${(Number(sc.delta) || 0).toFixed(1)}`
                      : "N/A"}
                    )
                  </li>
                ))}
              </ul>
            </div>
          )}

          <Phase6SimulatorTools
            analysisId={selectedAnalysisId}
            onScenariosChanged={() => {
              if (apiMode === "live" && selectedAnalysisId) {
                void apiRequest<any>(
                  `/analyses/${encodeURIComponent(selectedAnalysisId)}/scenarios`,
                )
                  .then((rows) => {
                    const data = Array.isArray(rows) ? rows : (rows as any)?.data ?? [];
                    setSavedScenarios(data);
                  })
                  .catch(() => {});
              }
            }}
          />

          <Link className="text-link" href="/roadmap">
            See a learning path <ArrowRight size={14} />
          </Link>
        </GlassEffect>
      </div>
    </>
  );
}

type AssessmentQuestion = {
  id: string;
  prompt: string;
  options: string[];
  points: number;
};

type AssessmentStartPayload = {
  attempt_id: string;
  skill_id: string;
  skill_name: string;
  content_origin: string;
  is_validated_exam: boolean;
  validation_warning?: string;
  disclaimer: string;
  questions: AssessmentQuestion[];
};

type AssessmentResult = {
  attempt_id?: string;
  skill_id?: string;
  skill_name?: string;
  score?: number;
  measured_level?: number;
  percentage?: number;
  feedback?: string;
  content_origin?: string;
  is_validated_exam?: boolean;
  disclaimer?: string;
  rubric_breakdown?: Array<{
    question_id: string;
    prompt: string;
    selected_option: number | null;
    correct_option: number;
    is_correct: boolean;
    explanation: string;
  }>;
  submitted_at?: string | null;
};

const VALIDATION_SKILLS = [
  "SQL",
  "Python",
  "Docker",
  "Kubernetes",
  "Machine Learning",
  "React",
  "TypeScript",
];

function Assessment() {
  const [selectedSkill, setSelectedSkill] = useState("SQL");
  const [activeQuiz, setActiveQuiz] = useState<AssessmentStartPayload | null>(null);
  const [answersMap, setAnswersMap] = useState<Record<string, number>>({});
  const [practicalNote, setPracticalNote] = useState("");
  const [result, setResult] = useState<AssessmentResult | null>(null);
  const [history, setHistory] = useState<AssessmentResult[]>([]);
  const [loadingQuiz, setLoadingQuiz] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (apiMode !== "live") return;
    apiRequest<AssessmentResult[]>("/skills/assessments/history")
      .then(setHistory)
      .catch(() => {
        /* ignore history initial load failure */
      });
  }, []);

  const startDiagnostic = async (skillName: string) => {
    setSelectedSkill(skillName);
    setError("");
    setResult(null);
    setAnswersMap({});
    setPracticalNote("");

    if (apiMode === "mock") {
      setActiveQuiz({
        attempt_id: "mock-attempt-1",
        skill_id: skillName.toLowerCase(),
        skill_name: skillName,
        content_origin: "curated_practice",
        is_validated_exam: false,
        validation_warning:
          "Sample practice mode only—not a validated credential.",
        disclaimer: "Practice assessment for self-reflection only.",
        questions: quiz.map((q, idx) => ({
          id: `mock-q-${idx + 1}`,
          prompt: q.prompt,
          options: q.options,
          points: 10,
        })),
      });
      return;
    }

    setLoadingQuiz(true);
    try {
      const payload = await apiRequest<AssessmentStartPayload>(
        `/skills/${encodeURIComponent(skillName.toLowerCase())}/assessment`,
      );
      setActiveQuiz(payload);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load skill assessment.",
      );
    } finally {
      setLoadingQuiz(false);
    }
  };

  const submitDiagnostic = async () => {
    if (!activeQuiz || submitting) return;
    if (Object.keys(answersMap).length === 0) {
      setError("Select at least one answer before submitting.");
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      if (apiMode === "mock") {
        const correct = activeQuiz.questions.filter(
          (q, idx) => answersMap[q.id] === quiz[idx]?.answer,
        ).length;
        const pct = Math.round((correct / Math.max(1, activeQuiz.questions.length)) * 100);
        setResult({
          skill_name: activeQuiz.skill_name,
          score: pct,
          measured_level: pct,
          content_origin: "curated_practice",
          is_validated_exam: false,
          feedback: `Mock practice score: ${correct}/${activeQuiz.questions.length} (${pct}%).`,
        });
      } else {
        const res = await apiRequest<AssessmentResult>(
          `/skills/${encodeURIComponent(activeQuiz.skill_id)}/assessment`,
          {
            method: "POST",
            body: JSON.stringify({
              attempt_id: activeQuiz.attempt_id,
              answers: answersMap,
              practical_note: practicalNote.trim() || undefined,
            }),
          },
        );
        setResult(res);
        setHistory((prev) => [res, ...prev]);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Assessment submission failed.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <PageHeading
        title="Check what you know today."
        eyebrow="SKILL VALIDATION STUDIO"
        description="Dynamic curated practice checks with server-side rubric grading. Recorded separately as non-certified assessment_evidence."
      />
      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}

      <GlassEffect style={{ padding: "1.25rem", marginBottom: "1rem" }}>
        <span className="eyebrow">CHOOSE SKILL DIAGNOSTIC</span>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: "0.5rem",
            marginTop: "0.6rem",
          }}
        >
          {VALIDATION_SKILLS.map((skill) => (
            <button
              key={skill}
              type="button"
              className={`chip ${selectedSkill === skill && activeQuiz ? "active" : ""}`}
              onClick={() => void startDiagnostic(skill)}
            >
              {skill}
            </button>
          ))}
        </div>
      </GlassEffect>

      {loadingQuiz ? (
        <GlassEffect className="live-resource-state" role="status">
          <span className="eyebrow">LOADING ASSESSMENT</span>
          <p>Fetching diagnostic questions from backend rubric service…</p>
        </GlassEffect>
      ) : !activeQuiz ? (
        <GlassEffect className="quiz-start">
          <div className="quiz-start-mark">
            <Target size={24} />
          </div>
          <span className="eyebrow">PRACTICE CHECKS · NON-CERTIFICATION</span>
          <h2>Validate practical concepts with transparent rubrics.</h2>
          <p>
            Select a skill above to load questions from the backend validation
            service. Answer keys are never sent to the browser before submission.
          </p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void startDiagnostic(selectedSkill)}
          >
            Start {selectedSkill} check <ArrowRight size={14} />
          </button>
        </GlassEffect>
      ) : (
        <>
          <GlassEffect style={{ padding: "1rem", marginBottom: "1rem" }}>
            <span className="eyebrow">
              {activeQuiz.skill_name.toUpperCase()} ·{" "}
              {activeQuiz.content_origin.toUpperCase()} · VALIDATED EXAM:{" "}
              {activeQuiz.is_validated_exam ? "YES" : "NO"}
            </span>
            <p className="text-body opacity-85 mt-1">
              {activeQuiz.validation_warning ?? activeQuiz.disclaimer}
            </p>
          </GlassEffect>

          <div className="quiz-grid">
            {activeQuiz.questions.map((q, index) => (
              <GlassEffect className="quiz-question" key={q.id}>
                <div>
                  <span className="eyebrow">
                    QUESTION {String(index + 1).padStart(2, "0")} · {q.points} PTS
                  </span>
                  <h2>{q.prompt}</h2>
                </div>
                <fieldset disabled={Boolean(result) || submitting}>
                  <legend className="sr-only">Choose an answer</legend>
                  {q.options.map((option, choice) => {
                    const breakdown = result?.rubric_breakdown?.find(
                      (b) => b.question_id === q.id,
                    );
                    const cls = [
                      "quiz-option",
                      answersMap[q.id] === choice ? "selected" : "",
                      breakdown && choice === breakdown.correct_option ? "correct" : "",
                      breakdown &&
                      answersMap[q.id] === choice &&
                      choice !== breakdown.correct_option
                        ? "incorrect"
                        : "",
                    ]
                      .filter(Boolean)
                      .join(" ");
                    return (
                      <label className={cls} key={option}>
                        <input
                          type="radio"
                          name={`q-${q.id}`}
                          checked={answersMap[q.id] === choice}
                          onChange={() =>
                            setAnswersMap((prev) => ({ ...prev, [q.id]: choice }))
                          }
                        />
                        <span className="option-letter">
                          {String.fromCharCode(65 + choice)}
                        </span>
                        {option}
                      </label>
                    );
                  })}
                </fieldset>
              </GlassEffect>
            ))}
          </div>

          {!result ? (
            <div style={{ display: "grid", gap: "0.75rem", marginTop: "0.9rem" }}>
              <input
                className="input"
                placeholder="Optional practical implementation note for your Skill Passport…"
                value={practicalNote}
                onChange={(e) => setPracticalNote(e.target.value)}
              />
              <div>
                <button
                  className="btn btn-primary"
                  type="button"
                  disabled={submitting || Object.keys(answersMap).length === 0}
                  onClick={() => void submitDiagnostic()}
                >
                  {submitting ? "Grading…" : "Submit answers for rubric grading"}{" "}
                  <ArrowRight size={14} />
                </button>
              </div>
            </div>
          ) : (
            <GlassEffect className="assessment-result" style={{ marginTop: "1rem" }}>
              <span className="eyebrow">
                {result.content_origin?.toUpperCase() ?? "PRACTICE"} · NOT A VALIDATED EXAM
              </span>
              <h2>
                {result.skill_name}: {Math.round(result.score ?? result.percentage ?? 0)}%
              </h2>
              <p>{result.feedback}</p>
              {result.rubric_breakdown?.map((item) => (
                <div
                  key={item.question_id}
                  style={{
                    marginTop: "0.5rem",
                    padding: "0.55rem 0.75rem",
                    borderRadius: "8px",
                    background: "rgba(255,255,255,0.03)",
                  }}
                >
                  <strong>
                    {item.is_correct ? "✓ Correct" : "✗ Missed"}:
                  </strong>{" "}
                  {item.explanation}
                </div>
              ))}
              <button
                className="text-link"
                type="button"
                style={{ marginTop: "0.75rem" }}
                onClick={() => void startDiagnostic(selectedSkill)}
              >
                <RotateCcw size={13} /> Retake {selectedSkill} check
              </button>
            </GlassEffect>
          )}
        </>
      )}

      {history.length > 0 && (
        <GlassEffect style={{ padding: "1.25rem", marginTop: "1rem" }}>
          <span className="eyebrow">SAVED ASSESSMENT HISTORY (ASSESSMENT_EVIDENCE)</span>
          <ul style={{ paddingLeft: "1.1rem", marginTop: "0.5rem" }}>
            {history.slice(0, 10).map((item, idx) => (
              <li key={`${item.attempt_id ?? idx}`}>
                <strong>{item.skill_name ?? item.skill_id}</strong>:{" "}
                {Math.round(item.percentage ?? item.score ?? 0)}% ·{" "}
                {item.content_origin ?? "curated_practice"}
                {item.submitted_at ? ` · ${item.submitted_at.slice(0, 16)}` : ""}
              </li>
            ))}
          </ul>
        </GlassEffect>
      )}
    </>
  );
}

type BackendRoadmapItem = {
  id: string;
  analysis_id?: string;
  phase: number;
  phase_name?: string;
  title: string;
  target_skill: string;
  roadmap_version?: number;
  order_index?: number;
  progress_status?: string;
  rationale?: string;
  prerequisites?: string[];
  resources?: Array<{ title?: string; url?: string; type?: string }>;
  practical_activity?: string | null;
  expected_deliverable?: string | null;
  verification_task?: string | null;
  estimated_hours?: number | null;
  user_notes?: string | null;
  completed?: boolean;
};

type RoadmapHistoryPayload = {
  analysis_id: string | null;
  versions: Array<{
    version: number;
    is_active: boolean;
    total_items: number;
    completed_items: number;
    created_at?: string | null;
  }>;
};

function RoadmapScreen() {
  const [liveItems, setLiveItems] = useState<BackendRoadmapItem[]>([]);
  const [versions, setVersions] = useState<RoadmapHistoryPayload["versions"]>([]);
  const [loading, setLoading] = useState(apiMode === "live");
  const [generating, setGenerating] = useState(false);
  const [weeklyHours, setWeeklyHours] = useState(8);
  const [notesDraft, setNotesDraft] = useState<Record<string, string>>({});
  const [errorMsg, setErrorMsg] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  // Fallback mock completion state strictly when apiMode === "mock"
  const [mockDone, setMockDone] = useState<Record<string, boolean>>({
    "SQL query patterns": true,
    "Relational data modeling": true,
  });

  const loadLiveRoadmap = async () => {
    setLoading(true);
    setErrorMsg("");
    try {
      const [rows, hist] = await Promise.all([
        apiRequest<BackendRoadmapItem[]>("/roadmaps"),
        apiRequest<RoadmapHistoryPayload>("/roadmaps/history").catch(() => ({
          analysis_id: null,
          versions: [],
        })),
      ]);
      setLiveItems(rows);
      setVersions(hist.versions ?? []);
      const nextNotes: Record<string, string> = {};
      for (const r of rows) {
        if (r.user_notes) nextNotes[r.id] = r.user_notes;
      }
      setNotesDraft(nextNotes);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Failed to load learning roadmap.",
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (apiMode === "live") {
      void loadLiveRoadmap();
    }
  }, []);

  const handleRegenerate = async () => {
    if (apiMode !== "live") return;
    setGenerating(true);
    setErrorMsg("");
    setStatusMsg("");
    try {
      await apiRequest("/roadmaps/generate", {
        method: "POST",
        body: JSON.stringify({ weekly_hours: weeklyHours }),
      });
      await loadLiveRoadmap();
      setStatusMsg(
        "Generated new Kahn-topological roadmap version (previous versions preserved).",
      );
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Failed to generate roadmap.",
      );
    } finally {
      setGenerating(false);
    }
  };

  const updateItemProgress = async (
    itemId: string,
    progressStatus: string,
    notes?: string,
  ) => {
    setErrorMsg("");
    setStatusMsg("");
    try {
      const updated = await apiRequest<BackendRoadmapItem>(
        `/roadmaps/items/${encodeURIComponent(itemId)}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            progress_status: progressStatus,
            user_notes: notes,
          }),
        },
      );
      setLiveItems((prev) =>
        prev.map((item) => (item.id === itemId ? updated : item)),
      );
      setStatusMsg(`Saved milestone progress (${progressStatus.replaceAll("_", " ")}).`);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Failed to update milestone.",
      );
    }
  };

  if (apiMode === "mock") {
    const total = roadmap.reduce((sum, phase) => sum + phase.items.length, 0);
    const completed = Object.values(mockDone).filter(Boolean).length;
    return (
      <>
        <PageHeading
          title="Build the evidence in phases."
          eyebrow="LEARNING ROADMAP · SAMPLE MOCK"
          description="Sample learning phases in mock mode."
        />
        <div className="roadmap-overview">
          <Metric
            label="CHECKPOINTS COMPLETE"
            value={`${completed}/${total}`}
            detail="Sample preview progress"
            accent="teal"
          />
        </div>
        <div className="roadmap-full">
          {roadmap.map((phase) => (
            <GlassEffect
              className="roadmap-full-card"
              key={phase.phase}
              style={{ "--phase-color": phase.color } as CSSProperties}
            >
              <div className="roadmap-full-marker">{phase.phase}</div>
              <div className="roadmap-full-head">
                <div>
                  <span className="eyebrow">
                    PHASE {phase.phase} · {phase.duration}
                  </span>
                  <h2>{phase.title}</h2>
                </div>
              </div>
              <ul>
                {phase.items.map((item) => (
                  <li key={item}>
                    <label>
                      <input
                        type="checkbox"
                        checked={Boolean(mockDone[item])}
                        onChange={(e) =>
                          setMockDone((prev) => ({
                            ...prev,
                            [item]: e.target.checked,
                          }))
                        }
                      />
                      <span>{item}</span>
                    </label>
                  </li>
                ))}
              </ul>
            </GlassEffect>
          ))}
        </div>
      </>
    );
  }

  const phasesMap = new Map<number, BackendRoadmapItem[]>();
  for (const item of liveItems) {
    const list = phasesMap.get(item.phase) ?? [];
    list.push(item);
    phasesMap.set(item.phase, list);
  }
  const phaseEntries = Array.from(phasesMap.entries()).sort((a, b) => a[0] - b[0]);
  const completedCount = liveItems.filter(
    (r) => r.completed || r.progress_status === "completed",
  ).length;
  const totalHours = liveItems.reduce((s, r) => s + (r.estimated_hours ?? 6), 0);
  const etaWeeks = Math.max(1, Math.round(totalHours / Math.max(1, weeklyHours)));

  return (
    <>
      <PageHeading
        title="Build the evidence in topological phases."
        eyebrow="ADAPTIVE LEARNING ROADMAP"
        description="Prerequisite-ordered milestones generated via Kahn's topological sort over your real skill gaps."
        action={
          <div style={{ display: "flex", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}>
            <input
              className="input"
              style={{ width: "86px" }}
              type="number"
              min="2"
              max="60"
              aria-label="Weekly study hours"
              value={weeklyHours}
              onChange={(e) => setWeeklyHours(Math.max(1, Number(e.target.value) || 8))}
            />
            <span className="text-caption opacity-75">hrs/wk</span>
            <button
              type="button"
              className="btn btn-primary"
              disabled={generating}
              onClick={() => void handleRegenerate()}
            >
              <Sparkles size={14} />{" "}
              {generating ? "Generating…" : "Generate new version"}
            </button>
          </div>
        }
      />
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

      {loading ? (
        <GlassEffect className="live-resource-state" role="status">
          <span className="eyebrow">LOADING ROADMAP</span>
          <p>Fetching prerequisite-ordered milestones from PostgreSQL…</p>
        </GlassEffect>
      ) : !liveItems.length ? (
        <GlassEffect className="live-resource-state">
          <span className="eyebrow">NO ROADMAP ITEMS YET</span>
          <p>
            Run a compatibility analysis or paste a job description first, then
            generate your prerequisite-ordered roadmap.
          </p>
          <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
            <Link className="btn btn-ghost" href="/analyzer">
              Analyze a job description <ArrowRight size={14} />
            </Link>
            <button
              type="button"
              className="btn btn-primary"
              disabled={generating}
              onClick={() => void handleRegenerate()}
            >
              Generate from latest analysis
            </button>
          </div>
        </GlassEffect>
      ) : (
        <>
          <div className="roadmap-overview">
            <Metric
              label="MILESTONES COMPLETE"
              value={`${completedCount}/${liveItems.length}`}
              detail="Persisted in PostgreSQL"
              accent="teal"
            />
            <Metric
              label="ESTIMATED HORIZON"
              value={etaWeeks}
              suffix=" wks"
              detail={`${totalHours}h total at ${weeklyHours}h/wk`}
              accent="blue"
            />
            <Metric
              label="ACTIVE VERSION"
              value={`v${liveItems[0]?.roadmap_version ?? 1}`}
              detail={`${versions.length} preserved version(s)`}
              accent="purple"
            />
            <Metric
              label="ORDERING ENGINE"
              value="KAHN DAG"
              detail="Prerequisites unlocked first"
              accent="amber"
            />
          </div>

          <div className="roadmap-full">
            {phaseEntries.map(([phaseNum, items]) => {
              const phaseDone = items.filter(
                (i) => i.completed || i.progress_status === "completed",
              ).length;
              return (
                <GlassEffect className="roadmap-full-card" key={phaseNum}>
                  <div className="roadmap-full-marker">{phaseNum}</div>
                  <div className="roadmap-full-head">
                    <div>
                      <span className="eyebrow">
                        PHASE {phaseNum} · KAHN TOPOLOGICAL TIER
                      </span>
                      <h2>
                        {items[0]?.phase_name ?? `Phase ${phaseNum}`}
                      </h2>
                    </div>
                    <span className="phase-completion">
                      {phaseDone}/{items.length} complete
                    </span>
                  </div>

                  <div style={{ display: "grid", gap: "0.85rem" }}>
                    {items.map((item) => (
                      <div
                        key={item.id}
                        style={{
                          padding: "0.85rem",
                          borderRadius: "10px",
                          background: "rgba(255,255,255,0.03)",
                          border: "1px solid rgba(255,255,255,0.07)",
                          display: "grid",
                          gap: "0.45rem",
                        }}
                      >
                        <div
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            gap: "0.75rem",
                            flexWrap: "wrap",
                            alignItems: "center",
                          }}
                        >
                          <label style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                            <input
                              type="checkbox"
                              checked={Boolean(
                                item.completed || item.progress_status === "completed",
                              )}
                              onChange={(e) =>
                                void updateItemProgress(
                                  item.id,
                                  e.target.checked ? "completed" : "not_started",
                                  notesDraft[item.id],
                                )
                              }
                            />
                            <strong>{item.title}</strong>
                          </label>
                          <select
                            className="input"
                            style={{ maxWidth: "155px" }}
                            value={item.progress_status ?? "not_started"}
                            onChange={(e) =>
                              void updateItemProgress(
                                item.id,
                                e.target.value,
                                notesDraft[item.id],
                              )
                            }
                          >
                            <option value="not_started">Not started</option>
                            <option value="in_progress">In progress</option>
                            <option value="completed">Completed</option>
                            <option value="skipped">Skipped</option>
                          </select>
                        </div>

                        {item.rationale && (
                          <p className="text-secondary opacity-85">
                            {item.rationale}
                          </p>
                        )}
                        {(item.prerequisites?.length ?? 0) > 0 && (
                          <div className="prerequisite-chips">
                            <span>PREREQUISITE</span>
                            {item.prerequisites?.map((p) => (
                              <i key={p}>{p}</i>
                            ))}
                          </div>
                        )}
                        {item.practical_activity && (
                          <p className="text-secondary opacity-80">
                            <strong>Practical build:</strong> {item.practical_activity}
                          </p>
                        )}
                        {item.expected_deliverable && (
                          <p className="text-secondary opacity-80">
                            <strong>Deliverable:</strong> {item.expected_deliverable}
                          </p>
                        )}

                        {(item.resources?.length ?? 0) > 0 && (
                          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem" }}>
                            {item.resources?.map((res, rIdx) => (
                              <a
                                key={`${item.id}-r-${rIdx}`}
                                href={res.url ?? "#"}
                                target="_blank"
                                rel="noreferrer"
                                className="chip"
                              >
                                {res.title ?? res.url ?? "Documentation"}{" "}
                                <ArrowUpRight size={12} />
                              </a>
                            ))}
                          </div>
                        )}

                        <div style={{ display: "flex", gap: "0.5rem", marginTop: "0.2rem" }}>
                          <input
                            className="input"
                            placeholder="Personal milestone notes…"
                            value={notesDraft[item.id] ?? ""}
                            onChange={(e) =>
                              setNotesDraft((prev) => ({
                                ...prev,
                                [item.id]: e.target.value,
                              }))
                            }
                          />
                          <button
                            type="button"
                            className="btn btn-ghost"
                            onClick={() =>
                              void updateItemProgress(
                                item.id,
                                item.progress_status ?? "not_started",
                                notesDraft[item.id] ?? "",
                              )
                            }
                          >
                            Save note
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </GlassEffect>
              );
            })}
          </div>
        </>
      )}
    </>
  );
}
export function GrowthScreen({ route }: { route: string }) {
  const root = route.split("/").filter(Boolean)[0] ?? "workspace";
  if (root === "workspace") return <WorkspaceScreen />;
  if (root === "roles") return <RoleMatcher />;
  if (root === "simulator") return <Simulator />;
  if (root === "assessment") return <Assessment />;
  if (root === "roadmap") return <RoadmapScreen />;
  if (root === "market") return <MarketScreen />;
  if (root === "reports") return <ReportsScreen />;
  return null;
}
