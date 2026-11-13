"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  Clock,
  Compass,
  GitBranch,
  History,
  Plus,
  RefreshCw,
} from "lucide-react";
import { GlassEffect } from "@/components/ui/glass-effect";
import { FeedbackWidget, Metric, PageHeading } from "@/components/app/screen-shared";
import { apiMode } from "@/lib/api";
import {
  fetchCareerPathways,
  fetchCareerPlans,
  fetchEvidenceGraph,
  fetchLongitudinalAnalytics,
  recordProductAnalyticsEvent,
  resolveEvidenceConflict,
  saveCareerPlan,
  updateCareerMilestone,
  type CareerPathwaysPayload,
  type CareerPlanItem,
  type EvidenceGraphPayload,
  type LongitudinalAnalyticsPayload,
} from "@/lib/phase6-api";

export function EvidenceIntelligenceScreen() {
  const [graph, setGraph] = useState<EvidenceGraphPayload | null>(null);
  const [longitudinal, setLongitudinal] = useState<LongitudinalAnalyticsPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [resolvingKey, setResolvingKey] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    if (apiMode === "mock") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [g, l] = await Promise.all([fetchEvidenceGraph(), fetchLongitudinalAnalytics()]);
      setGraph(g);
      setLongitudinal(l);
      void recordProductAnalyticsEvent({ feature: "evidence_graph", action: "viewed" }).catch(() => {});
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load evidence intelligence.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleResolveConflict = async (
    conflictKey: string,
    conflictType: string,
    status: "kept_both" | "dismissed" | "needs_update",
  ) => {
    setResolvingKey(conflictKey);
    setError("");
    try {
      await resolveEvidenceConflict({
        conflict_key: conflictKey,
        conflict_type: conflictType,
        status,
        resolution_note: `Candidate reviewed and marked ${status}.`,
      });
      setStatusMsg(`Conflict marked as ${status} (original evidence remains preserved).`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not record conflict review.");
    } finally {
      setResolvingKey(null);
    }
  };

  return (
    <>
      <PageHeading
        title="Evidence graph & skill history."
        eyebrow="EVIDENCE INTELLIGENCE 2.0"
        description="Trace every skill claim to its source, resolve contradictions without silent deletion, and track longitudinal growth over time."
        action={
          <button type="button" className="btn btn-ghost" style={{ minHeight: 44 }} onClick={() => void loadAll()}>
            <RefreshCw size={14} /> Refresh graph
          </button>
        }
      />

      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}
      {statusMsg && (
        <p style={{ color: "var(--teal)", marginBottom: "0.75rem" }} role="status">
          {statusMsg}
        </p>
      )}

      {loading ? (
        <GlassEffect className="live-resource-state" role="status">
          <span className="eyebrow">LOADING EVIDENCE GRAPH</span>
          <p>Building provenance nodes, freshness windows, and skill history…</p>
        </GlassEffect>
      ) : apiMode === "mock" ? (
        <GlassEffect style={{ padding: "1.25rem" }}>
          <span className="eyebrow">MOCK MODE</span>
          <p>Connect to live backend mode to inspect your PostgreSQL provenance graph and longitudinal timeline.</p>
        </GlassEffect>
      ) : (
        <>
          <div className="screen-metrics">
            <Metric
              label="GRAPH NODES"
              value={graph?.summary?.total_nodes ?? 0}
              detail={`${graph?.summary?.total_edges ?? 0} provenance edges`}
              accent="blue"
            />
            <Metric
              label="PENDING CONFLICTS"
              value={graph?.summary?.pending_conflicts ?? 0}
              detail={`${graph?.summary?.resolved_conflicts ?? 0} reviewed`}
              accent="amber"
            />
            <Metric
              label="STALE SIGNALS"
              value={graph?.freshness_summary?.stale_count ?? 0}
              detail={`${graph?.freshness_summary?.fresh_count ?? 0} fresh skills`}
              accent="purple"
            />
            <Metric
              label="HISTORY EVENTS"
              value={longitudinal?.history_events_count ?? 0}
              detail={`${longitudinal?.skills_needing_reassessment?.length ?? 0} reassessment suggestions`}
              accent="teal"
            />
          </div>

          <div style={{ display: "grid", gap: "1rem", marginBottom: "1rem" }}>
            <GlassEffect style={{ padding: "1.25rem" }}>
              <div className="panel-heading">
                <div>
                  <span className="eyebrow">CONTRADICTION & FRESHNESS REVIEW</span>
                  <h2>Detected evidence conflicts</h2>
                </div>
              </div>
              {(graph?.conflicts ?? []).length ? (
                <div style={{ display: "grid", gap: "0.75rem" }}>
                  {(graph?.conflicts ?? []).map((c) => (
                    <div
                      key={c.conflict_key}
                      style={{
                        padding: "0.85rem",
                        borderRadius: "10px",
                        border: "1px solid rgba(255,255,255,0.1)",
                        display: "grid",
                        gap: "0.45rem",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem" }}>
                        <strong style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem" }}>
                          <AlertTriangle size={14} /> {c.title}
                        </strong>
                        <span className="chip active">{c.resolution_status}</span>
                      </div>
                      <p style={{ fontSize: "0.88rem", opacity: 0.85, margin: 0 }}>{c.details}</p>
                      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", marginTop: "0.25rem" }}>
                        {(["kept_both", "needs_update", "dismissed"] as const).map((st) => (
                          <button
                            key={st}
                            type="button"
                            className="btn btn-ghost"
                            style={{ minHeight: 44 }}
                            disabled={resolvingKey === c.conflict_key}
                            onClick={() => void handleResolveConflict(c.conflict_key, c.conflict_type, st)}
                          >
                            <Check size={13} /> Mark {st.replaceAll("_", " ")}
                          </button>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <p style={{ opacity: 0.78 }}>No contradictions detected across your resume, profile, assessments, and portfolio.</p>
              )}
            </GlassEffect>

            <GlassEffect style={{ padding: "1.25rem" }}>
              <span className="eyebrow">LONGITUDINAL PROGRESSION</span>
              <h2 style={{ marginTop: "0.25rem" }}>Append-only skill timeline</h2>
              {(longitudinal?.progression_by_skill ?? []).length ? (
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "0.65rem", marginBottom: "1rem" }}>
                  {(longitudinal?.progression_by_skill ?? []).slice(0, 12).map((p) => (
                    <div
                      key={p.canonical_skill_id}
                      style={{ padding: "0.7rem", borderRadius: "10px", border: "1px solid rgba(255,255,255,0.09)" }}
                    >
                      <strong>{p.skill_name}</strong>
                      <div style={{ fontSize: "0.82rem", opacity: 0.85, marginTop: "0.25rem" }}>
                        {p.events_count} events ·{" "}
                        {p.current_proficiency != null ? `${Math.round(p.current_proficiency)}%` : "unscored"}
                        {p.delta != null ? ` (${p.delta >= 0 ? "+" : ""}${Math.round(p.delta)}%)` : ""}
                      </div>
                    </div>
                  ))}
                </div>
              ) : null}

              {(longitudinal?.timeline ?? []).length ? (
                <ul style={{ listStyle: "none", padding: 0, display: "grid", gap: "0.55rem" }}>
                  {(longitudinal?.timeline ?? []).slice(0, 20).map((ev) => (
                    <li
                      key={ev.id}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        flexWrap: "wrap",
                        gap: "0.5rem",
                        padding: "0.65rem 0.85rem",
                        borderRadius: "8px",
                        border: "1px solid rgba(255,255,255,0.08)",
                      }}
                    >
                      <span>
                        <History size={13} style={{ marginRight: "0.35rem" }} />
                        <strong>{ev.skill_name}</strong> — {ev.event_type.replaceAll("_", " ")} ({ev.source_type})
                        {ev.proficiency_value != null ? ` · ${Math.round(ev.proficiency_value)}%` : ""}
                      </span>
                      <small style={{ opacity: 0.72 }}>{ev.recorded_at ? ev.recorded_at.slice(0, 10) : "—"}</small>
                    </li>
                  ))}
                </ul>
              ) : (
                <p style={{ opacity: 0.78 }}>No longitudinal history events yet. Upload a resume or take an assessment to record events.</p>
              )}
            </GlassEffect>

            <GlassEffect style={{ padding: "1.25rem" }}>
              <span className="eyebrow">PROVENANCE GRAPH ENTITIES</span>
              <h2 style={{ marginTop: "0.25rem" }}>Connected evidence nodes ({graph?.nodes.length ?? 0})</h2>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", marginTop: "0.5rem" }}>
                {(graph?.nodes ?? []).slice(0, 36).map((n) => (
                  <span key={n.id} className="chip" title={n.node_type}>
                    <GitBranch size={11} style={{ marginRight: "0.25rem" }} />
                    {n.node_type}: {n.label}
                  </span>
                ))}
              </div>
            </GlassEffect>
          </div>
          <FeedbackWidget targetType="extraction" />
        </>
      )}
    </>
  );
}

export function CareerStrategyScreen() {
  const [pathways, setPathways] = useState<CareerPathwaysPayload | null>(null);
  const [plans, setPlans] = useState<CareerPlanItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [savingPlan, setSavingPlan] = useState(false);

  const loadAll = useCallback(async () => {
    if (apiMode === "mock") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [pw, pl] = await Promise.all([fetchCareerPathways(), fetchCareerPlans()]);
      setPathways(pw);
      setPlans(pl.plans ?? []);
      void recordProductAnalyticsEvent({ feature: "career_strategy", action: "viewed" }).catch(() => {});
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load career strategy.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const adoptPathway = async (pw: CareerPathwaysPayload["pathways"][number]) => {
    setSavingPlan(true);
    setError("");
    try {
      const created = await saveCareerPlan({
        title: `${pw.target_role} Strategy Plan`,
        pathway_id: pw.pathway_id,
        target_role: pw.target_role,
        stages: pw.stages,
        assumptions: ["Generated from verified skills and candidate interests.", "Advisory pathway — milestones editable by candidate."],
        initial_milestones: pw.stages.map((st) => ({
          title: `${st.role_title}: ${st.focus}`,
          milestone_type: "learning_module",
          target_skill: pw.required_additional_skills?.[0] ?? null,
        })),
      });
      setStatusMsg(`Saved Career Plan "${created.title}" (v${created.version}).`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save career plan.");
    } finally {
      setSavingPlan(false);
    }
  };

  const toggleMilestone = async (id: string, currentStatus: string) => {
    const next = currentStatus === "completed" ? "in_progress" : "completed";
    setError("");
    try {
      await updateCareerMilestone(id, { status: next });
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update milestone.");
    }
  };

  return (
    <>
      <PageHeading
        title="Long-horizon career strategy & milestones."
        eyebrow="CAREER STRATEGY SYSTEM"
        description="Explore personalized transition pathways grounded in your evidence and save versioned multi-stage plans with measurable milestones."
      />

      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}
      {statusMsg && (
        <p style={{ color: "var(--teal)", marginBottom: "0.75rem" }} role="status">
          {statusMsg}
        </p>
      )}

      {loading ? (
        <GlassEffect className="live-resource-state" role="status">
          <span className="eyebrow">COMPUTING PATHWAYS</span>
          <p>Evaluating career transition pathways against verified skill evidence…</p>
        </GlassEffect>
      ) : (
        <div style={{ display: "grid", gap: "1rem" }}>
          <GlassEffect style={{ padding: "1.25rem" }}>
            <span className="eyebrow">PERSONALIZED TRANSITION PATHWAYS</span>
            <h2 style={{ marginTop: "0.25rem" }}>Recommended multi-stage trajectories</h2>
            {pathways?.status !== "ready" ? (
              <p style={{ opacity: 0.85 }}>{pathways?.message || "Add resume skills or profile targets to unlock pathways."}</p>
            ) : (
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: "0.85rem", marginTop: "0.75rem" }}>
                {pathways.pathways.map((pw) => (
                  <div
                    key={pw.pathway_id}
                    style={{
                      padding: "0.95rem",
                      borderRadius: "12px",
                      border: "1px solid rgba(255,255,255,0.1)",
                      display: "grid",
                      gap: "0.5rem",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <strong>
                        <Compass size={14} style={{ marginRight: "0.35rem" }} />
                        {pw.target_role}
                      </strong>
                      <span className="chip active">
                        {Math.round(pw.comparison_metrics?.skill_overlap_pct ?? 0)}% overlap
                      </span>
                    </div>
                    <p style={{ fontSize: "0.85rem", opacity: 0.82, margin: 0 }}>{pw.explanation}</p>
                    <small style={{ opacity: 0.78 }}>
                      Matched: {(pw.transferable_skills ?? []).join(", ") || "None"} · Gaps:{" "}
                      {(pw.required_additional_skills ?? []).join(", ") || "None"}
                    </small>
                    <button
                      type="button"
                      className="btn btn-primary"
                      style={{ minHeight: 44 }}
                      disabled={savingPlan}
                      onClick={() => void adoptPathway(pw)}
                    >
                      <Plus size={14} /> Adopt as versioned career plan
                    </button>
                  </div>
                ))}
              </div>
            )}
          </GlassEffect>

          <GlassEffect style={{ padding: "1.25rem" }}>
            <span className="eyebrow">ACTIVE PLANS & MILESTONES</span>
            <h2 style={{ marginTop: "0.25rem" }}>Saved career plans ({plans.length})</h2>
            {plans.length === 0 ? (
              <p style={{ opacity: 0.78 }}>No career plans saved yet. Adopt a pathway above to track milestones.</p>
            ) : (
              <div style={{ display: "grid", gap: "0.85rem", marginTop: "0.75rem" }}>
                {plans.map((plan) => (
                  <div
                    key={plan.id}
                    style={{ padding: "0.95rem", borderRadius: "12px", border: "1px solid rgba(255,255,255,0.1)" }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem" }}>
                      <strong>
                        {plan.title} — {plan.target_role}
                      </strong>
                      <span className="chip">
                        v{plan.version} · {plan.revision_history.length} prior revisions
                      </span>
                    </div>
                    <div style={{ display: "grid", gap: "0.45rem", marginTop: "0.65rem" }}>
                      {plan.milestones.map((ms) => (
                        <button
                          key={ms.id}
                          type="button"
                          className="btn btn-ghost"
                          style={{ justifyContent: "space-between", minHeight: 44, textAlign: "left" }}
                          onClick={() => void toggleMilestone(ms.id, ms.status)}
                        >
                          <span>
                            {ms.status === "completed" ? <Check size={14} /> : <Clock size={14} />} {ms.title}
                          </span>
                          <span className={`chip ${ms.status === "completed" ? "active" : ""}`}>{ms.status}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </GlassEffect>

          <FeedbackWidget targetType="pathway" />
        </div>
      )}
    </>
  );
}
