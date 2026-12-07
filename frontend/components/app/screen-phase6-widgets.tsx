"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Bell, Check, GitCompare, ShieldAlert, Sparkles, X } from "lucide-react";
import { GlassEffect } from "@/components/ui/glass-effect";
import { apiMode } from "@/lib/api";
import {
  approveCopilotAction,
  checkMarketSubscriptions,
  compareSavedScenarios,
  createMarketSubscription,
  fetchAgentCollaboration,
  fetchCopilotActions,
  fetchMarketCompare,
  fetchMarketObservatory,
  fetchMarketSubscriptions,
  fetchProactiveCopilot,
  interveneAgentRun,
  optimizeScenarioStrategy,
  proposeCopilotAction,
  rejectCopilotAction,
  restoreScenario,
  softDeleteScenario,
  type AgentCollaborationPayload,
  type CopilotActionProposalItem,
  type ScenarioOptimizerResult,
} from "@/lib/phase6-api";

export function Phase6SimulatorTools({
  analysisId,
  onScenariosChanged,
}: {
  analysisId?: string;
  onScenariosChanged?: () => void;
}) {
  const [strategyMode, setStrategyMode] = useState("highest_roi");
  const [optResult, setOptResult] = useState<ScenarioOptimizerResult | null>(null);
  const [compareData, setCompareData] = useState<Array<Record<string, unknown>>>([]);
  const [deletedId, setDeletedId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const runOptimizer = async () => {
    if (apiMode === "mock" || !analysisId) return;
    setBusy(true);
    setStatusMsg("");
    try {
      const res = await optimizeScenarioStrategy(analysisId, {
        strategy_mode: strategyMode,
        weekly_hours: 10,
        horizon_weeks: 6,
      });
      setOptResult(res);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Optimizer unavailable.");
    } finally {
      setBusy(false);
    }
  };

  const runCompare = async () => {
    if (apiMode === "mock" || !analysisId) return;
    setBusy(true);
    try {
      const res = await compareSavedScenarios(analysisId);
      setCompareData(res.scenarios ?? []);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Could not compare scenarios.");
    } finally {
      setBusy(false);
    }
  };

  if (apiMode === "mock" || !analysisId) return null;

  return (
    <div style={{ marginTop: "1rem", display: "grid", gap: "0.75rem" }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", alignItems: "center" }}>
        <select
          value={strategyMode}
          onChange={(e) => setStrategyMode(e.target.value)}
          style={{ minHeight: 44 }}
          aria-label="Strategy optimization mode"
        >
          <option value="highest_roi">Highest score leverage</option>
          <option value="fastest_improvement">Fastest effort ratio</option>
          <option value="foundational_first">Foundational prerequisites first</option>
          <option value="role_specialization">Core role specialization</option>
        </select>
        <button type="button" className="btn btn-primary" style={{ minHeight: 44 }} disabled={busy} onClick={() => void runOptimizer()}>
          <Sparkles size={14} /> Optimize sequence
        </button>
        <button type="button" className="btn btn-ghost" style={{ minHeight: 44 }} disabled={busy} onClick={() => void runCompare()}>
          <GitCompare size={14} /> Compare saved
        </button>
      </div>

      {statusMsg && <small style={{ opacity: 0.85 }}>{statusMsg}</small>}

      {optResult && (
        <div style={{ padding: "0.85rem", borderRadius: "10px", border: "1px solid rgba(255,255,255,0.1)" }}>
          <span className="eyebrow">{optResult.algorithm_version} · PROJECTED +{(Number(optResult.projected_gain) || 0).toFixed(1)} PTS</span>
          <ol className="text-secondary pl-5 my-2">
            {(optResult.recommended_sequence || []).slice(0, 5).map((step) => (
              <li key={step.skill_name}>
                <strong>{step.skill_name}</strong> (+{(Number(step.estimated_gain) || 0).toFixed(1)} pts · {step.estimated_hours ?? 0}h) — {step.rationale || "Optimized step"}
              </li>
            ))}
          </ol>
          <small style={{ opacity: 0.75 }}>{optResult.disclaimer || optResult.limitations || ""}</small>
        </div>
      )}

      {compareData.length > 0 && (
        <div style={{ padding: "0.85rem", borderRadius: "10px", border: "1px solid rgba(255,255,255,0.1)" }}>
          <span className="eyebrow">SCENARIO COMPARISON ({compareData.length})</span>
          <div style={{ display: "grid", gap: "0.4rem", marginTop: "0.45rem" }}>
            {compareData.map((s) => (
              <div key={String(s.id)} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "0.5rem" }}>
                <span className="text-secondary">
                  <strong>{String(s.name)}</strong>: {String(s.simulated_readiness ?? "—")}% (delta{" "}
                  {s.delta != null ? `${Number(s.delta) >= 0 ? "+" : ""}${Number(s.delta).toFixed(1)}` : "N/A"})
                </span>
                <button
                  type="button"
                  className="btn btn-ghost"
                  style={{ minHeight: 44 }}
                  onClick={() =>
                    void softDeleteScenario(String(s.id)).then(() => {
                      setDeletedId(String(s.id));
                      onScenariosChanged?.();
                      void runCompare();
                    })
                  }
                >
                  Delete
                </button>
              </div>
            ))}
          </div>
          {deletedId && (
            <button
              type="button"
              className="btn btn-ghost"
              style={{ minHeight: 44, marginTop: "0.45rem" }}
              onClick={() =>
                void restoreScenario(deletedId).then(() => {
                  setDeletedId(null);
                  onScenariosChanged?.();
                  void runCompare();
                })
              }
            >
              Undo delete
            </button>
          )}
        </div>
      )}
    </div>
  );
}

export function Phase6AgentCollaborationWidget({
  runId,
  status,
}: {
  runId: string;
  status: string;
}) {
  const [collab, setCollab] = useState<AgentCollaborationPayload | null>(null);
  const [note, setNote] = useState("");
  const [msg, setMsg] = useState("");

  const loadCollab = useCallback(async () => {
    if (apiMode === "mock" || !runId || runId === "—") return;
    try {
      const data = await fetchAgentCollaboration(runId);
      setCollab(data);
    } catch {
      /* run not yet persisted */
    }
  }, [runId]);

  useEffect(() => {
    if (status === "complete" || status === "partial") {
      void loadCollab();
    }
  }, [status, loadCollab]);

  const handleIntervene = async (action: "approve" | "request_clarification") => {
    try {
      const res = await interveneAgentRun(runId, { action, note: note.trim() || undefined });
      setMsg(`Run approval status: ${res.approval_status}`);
      setNote("");
      await loadCollab();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Intervention failed.");
    }
  };

  if (apiMode === "mock" || !collab) return null;

  return (
    <GlassEffect style={{ padding: "1.1rem", marginTop: "1rem" }}>
      <div className="panel-heading">
        <div>
          <span className="eyebrow">CONTROLLED COLLABORATION & VALIDATION GATE</span>
          <h3>Approval status: {collab.approval_status}</h3>
        </div>
      </div>
      {collab.verification_summary.checks?.length ? (
        <ul className="text-secondary pl-5 mb-3">
          {collab.verification_summary.checks.slice(0, 6).map((chk, idx) => (
            <li key={`${chk.name}-${idx}`}>
              [{chk.passed ? "PASS" : "WARN"}] {chk.name}
              {chk.detail ? ` — ${chk.detail}` : ""}
            </li>
          ))}
        </ul>
      ) : null}
      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
        <input
          style={{ flex: "1 1 200px", minHeight: 44 }}
          placeholder="Optional reviewer note"
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
        <button type="button" className="btn btn-primary" style={{ minHeight: 44 }} onClick={() => void handleIntervene("approve")}>
          <Check size={14} /> Approve run output
        </button>
        <button type="button" className="btn btn-ghost" style={{ minHeight: 44 }} onClick={() => void handleIntervene("request_clarification")}>
          Request clarification
        </button>
      </div>
      {msg && (
        <p style={{ color: "var(--teal)", marginTop: "0.5rem" }} role="status">
          {msg}
        </p>
      )}
    </GlassEffect>
  );
}

export function Phase6MarketObservatoryWidget() {
  const [observatory, setObservatory] = useState<Record<string, unknown> | null>(null);
  const [roleA, setRoleA] = useState("Backend Engineer");
  const [roleB, setRoleB] = useState("Machine Learning Engineer");
  const [cmp, setCmp] = useState<Record<string, unknown> | null>(null);
  const [subs, setSubs] = useState<Array<Record<string, unknown>>>([]);
  const [alerts, setAlerts] = useState<Array<Record<string, unknown>>>([]);
  const [watchKeyword, setWatchKeyword] = useState("Python");
  const [statusMsg, setStatusMsg] = useState("");

  const loadObs = useCallback(async () => {
    if (apiMode === "mock") return;
    try {
      const [obs, subRes] = await Promise.all([fetchMarketObservatory(), fetchMarketSubscriptions()]);
      setObservatory(obs);
      setSubs(subRes.subscriptions ?? []);
      setAlerts(subRes.alerts ?? []);
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    void loadObs();
  }, [loadObs]);

  if (apiMode === "mock") return null;

  return (
    <GlassEffect style={{ padding: "1.25rem", marginTop: "1rem", display: "grid", gap: "0.85rem" }}>
      <div>
        <span className="eyebrow">PHASE 6 · MARKET OBSERVATORY & WATCHLIST ALERTS</span>
        <h2>Role comparison & real-job watchlist</h2>
        {observatory?.disclaimer ? (
          <small style={{ opacity: 0.78 }}>{String(observatory.disclaimer)}</small>
        ) : null}
      </div>

      <div style={{ display: "flex", gap: "0.55rem", flexWrap: "wrap", alignItems: "center" }}>
        <input style={{ flex: "1 1 180px", minHeight: 44 }} value={roleA} onChange={(e) => setRoleA(e.target.value)} placeholder="Role A" />
        <input style={{ flex: "1 1 180px", minHeight: 44 }} value={roleB} onChange={(e) => setRoleB(e.target.value)} placeholder="Role B" />
        <button
          type="button"
          className="btn btn-ghost"
          style={{ minHeight: 44 }}
          onClick={() => void fetchMarketCompare(roleA, roleB).then(setCmp)}
        >
          Compare roles
        </button>
      </div>
      {cmp && (
        <small style={{ opacity: 0.85 }}>
          Compared <strong>{roleA}</strong> vs <strong>{roleB}</strong> — overlapping core skills:{" "}
          {Array.isArray(cmp.shared_skills) ? (cmp.shared_skills as string[]).join(", ") || "none yet" : "loaded"}
        </small>
      )}

      <div style={{ display: "flex", gap: "0.55rem", flexWrap: "wrap", alignItems: "center" }}>
        <input
          style={{ flex: "1 1 200px", minHeight: 44 }}
          value={watchKeyword}
          onChange={(e) => setWatchKeyword(e.target.value)}
          placeholder="Skill or role keyword to watch"
        />
        <button
          type="button"
          className="btn btn-primary"
          style={{ minHeight: 44 }}
          onClick={() =>
            void createMarketSubscription({ role_keyword: watchKeyword.trim() || "Engineer", min_demand: 1 }).then(() => {
              setStatusMsg(`Watchlist subscription created for "${watchKeyword}".`);
              void loadObs();
            })
          }
        >
          <Bell size={14} /> Subscribe alert
        </button>
        <button
          type="button"
          className="btn btn-ghost"
          style={{ minHeight: 44 }}
          onClick={() =>
            void checkMarketSubscriptions().then((res) => {
              setStatusMsg(`Checked watchlist (${String(res.new_alerts_created ?? 0)} new alerts).`);
              void loadObs();
            })
          }
        >
          Check alerts now
        </button>
      </div>
      {statusMsg && <small style={{ color: "var(--teal)" }}>{statusMsg}</small>}
      <small style={{ opacity: 0.78 }}>
        Active subscriptions: {subs.length} · Triggered alerts: {alerts.length}
      </small>
    </GlassEffect>
  );
}

export function Phase6CopilotPanels() {
  const [proactive, setProactive] = useState<{
    enabled: boolean;
    insights: Array<{ id: string; title: string; summary: string; recommended_route: string }>;
  } | null>(null);
  const [proposals, setProposals] = useState<CopilotActionProposalItem[]>([]);
  const [msg, setMsg] = useState("");

  const loadPanels = useCallback(async () => {
    if (apiMode === "mock") return;
    try {
      const [pro, act] = await Promise.all([fetchProactiveCopilot(), fetchCopilotActions()]);
      setProactive(pro);
      setProposals(act.proposals ?? []);
    } catch {
      /* ignore if session incomplete */
    }
  }, []);

  useEffect(() => {
    void loadPanels();
  }, [loadPanels]);

  const handleQuickProposal = async () => {
    try {
      await proposeCopilotAction({
        action_type: "create_market_subscription",
        title: "Watch Backend & AI Roles",
        rationale: "Keep track of newly ingested roles matching target transition.",
        payload: { role_keyword: "Backend", min_demand: 1 },
      });
      await loadPanels();
    } catch (err) {
      setMsg(err instanceof Error ? err.message : "Could not propose action.");
    }
  };

  if (apiMode === "mock") return null;

  return (
    <div style={{ display: "grid", gap: "0.75rem", marginBottom: "1rem" }}>
      {proactive?.enabled && proactive.insights.length > 0 && (
        <GlassEffect style={{ padding: "1rem" }}>
          <span className="eyebrow">PROACTIVE EVENT INSIGHTS</span>
          <div style={{ display: "grid", gap: "0.45rem", marginTop: "0.45rem" }}>
            {proactive.insights.slice(0, 3).map((ins) => (
              <div key={ins.id} style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem" }}>
                <span>
                  <ShieldAlert size={13} style={{ marginRight: "0.35rem" }} />
                  <strong>{ins.title}</strong> — {ins.summary}
                </span>
                <Link className="text-link" href={ins.recommended_route || "/evidence"}>
                  Review
                </Link>
              </div>
            ))}
          </div>
        </GlassEffect>
      )}

      <GlassEffect style={{ padding: "1rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem", alignItems: "center" }}>
          <span className="eyebrow">HUMAN-APPROVED ACTION PROPOSALS ({proposals.length})</span>
          <button type="button" className="btn btn-ghost" style={{ minHeight: 44 }} onClick={() => void handleQuickProposal()}>
            Propose market alert
          </button>
        </div>
        {msg && <p className="inline-error">{msg}</p>}
        {proposals.length > 0 && (
          <div style={{ display: "grid", gap: "0.45rem", marginTop: "0.55rem" }}>
            {proposals.slice(0, 4).map((p) => (
              <div
                key={p.id}
                style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem", padding: "0.5rem 0.75rem", borderRadius: "8px", border: "1px solid rgba(255,255,255,0.08)" }}
              >
                <span>
                  <strong>{p.title}</strong> · <span className="chip">{p.status}</span>
                </span>
                {p.status === "pending_approval" && (
                  <div style={{ display: "flex", gap: "0.4rem" }}>
                    <button
                      type="button"
                      className="btn btn-primary"
                      style={{ minHeight: 44 }}
                      onClick={() => void approveCopilotAction(p.id).then(() => loadPanels())}
                    >
                      <Check size={13} /> Approve
                    </button>
                    <button
                      type="button"
                      className="btn btn-ghost"
                      style={{ minHeight: 44 }}
                      onClick={() => void rejectCopilotAction(p.id).then(() => loadPanels())}
                    >
                      <X size={13} /> Reject
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </GlassEffect>
    </div>
  );
}

