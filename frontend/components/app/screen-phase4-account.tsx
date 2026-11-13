"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  Archive,
  Check,
  Download,
  KeyRound,
  Lock,
  Plus,
  Shield,
  Trash2,
} from "lucide-react";
import { GlassEffect } from "@/components/ui/glass-effect";
import { apiMode, apiRequest, setAccessToken } from "@/lib/api";
import { clearDemoSession } from "@/lib/auth";
import { useUiStore } from "@/lib/store";
import { Metric } from "@/components/app/screen-shared";
import { Phase6AdminPanels } from "@/components/app/screen-phase6-ecosystem";

const OUTCOME_STATUSES = [
  "saved",
  "applied",
  "screen",
  "interview",
  "offer",
  "hired",
  "rejected",
  "withdrawn",
  "no_response",
] as const;

export type Phase4OutcomeItem = {
  id: string;
  analysis_id?: string | null;
  job_id?: string | null;
  target_role: string;
  company: string;
  status: string;
  predicted_readiness?: number | null;
  application_date?: string | null;
  status_updated_at?: string | null;
  milestones?: Array<{
    at?: string;
    status?: string;
    note: string;
  }>;
  is_archived?: boolean;
  consent_research: boolean;
  consent_version?: string | null;
  comment?: string;
  note?: string;
};

type DueReminderItem = {
  outcome_id?: string;
  id?: string;
  target_role?: string;
  company?: string;
  status?: string;
  days_since_update?: number;
  message?: string;
};

export function LiveOutcomesScreen() {
  const [records, setRecords] = useState<Phase4OutcomeItem[]>([]);
  const [reminders, setReminders] = useState<DueReminderItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [formOpen, setFormOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [showArchived, setShowArchived] = useState(false);
  const [milestoneInputs, setMilestoneInputs] = useState<Record<string, string>>(
    {},
  );
  const [globalResearchConsent, setGlobalResearchConsent] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams();
      if (showArchived) qs.set("include_archived", "true");
      if (searchQuery.trim()) qs.set("search", searchQuery.trim());
      if (statusFilter) qs.set("status", statusFilter);
      const qStr = qs.toString() ? `?${qs.toString()}` : "";

      const [listRes, remRes, consentsRes] = await Promise.all([
        apiRequest<
          Phase4OutcomeItem[] | { outcomes?: Phase4OutcomeItem[]; data?: Phase4OutcomeItem[] }
        >(`/outcomes${qStr}`),
        apiRequest<DueReminderItem[] | { reminders?: DueReminderItem[] }>(
          "/outcomes/reminders/due",
        ).catch(() => []),
        apiRequest<{ consents?: Record<string, boolean> }>(
          "/settings/consents",
        ).catch(() => ({ consents: {} as Record<string, boolean> })),
      ]);

      const items = Array.isArray(listRes)
        ? listRes
        : Array.isArray(listRes?.outcomes)
          ? listRes.outcomes
          : Array.isArray(listRes?.data)
            ? listRes.data
            : [];
      const remItems = Array.isArray(remRes)
        ? remRes
        : Array.isArray(remRes?.reminders)
          ? remRes.reminders
          : [];
      setRecords(items);
      setReminders(remItems);
      setGlobalResearchConsent(Boolean(consentsRes?.consents?.research_outcomes));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load application outcomes.",
      );
    } finally {
      setLoading(false);
    }
  }, [searchQuery, showArchived, statusFilter]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleCreate = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const targetRole = String(data.get("target_role") ?? "").trim();
    const company = String(data.get("company") ?? "").trim();
    const statusVal = String(data.get("status") ?? "applied").trim();
    const appDate = String(data.get("application_date") ?? "").trim();
    const note = String(data.get("note") ?? "").trim();
    const consentResearch = data.get("consent_research") === "on";
    if (!targetRole || !company) return;

    setError("");
    setSaved("");
    try {
      await apiRequest("/outcomes", {
        method: "POST",
        body: JSON.stringify({
          target_role: targetRole,
          company,
          status: statusVal,
          application_date: appDate ? `${appDate}T00:00:00Z` : undefined,
          consent_research: consentResearch,
          comment: note || undefined,
        }),
      });
      form.reset();
      setFormOpen(false);
      setSaved("Application outcome recorded.");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to save outcome.");
    }
  };

  const handleStatusChange = async (id: string, nextStatus: string) => {
    setError("");
    setSaved("");
    try {
      await apiRequest(`/outcomes/${encodeURIComponent(id)}`, {
        method: "PATCH",
        body: JSON.stringify({ status: nextStatus }),
      });
      setSaved(`Updated outcome status to ${nextStatus}.`);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update status.");
    }
  };

  const handleAddMilestone = async (id: string) => {
    const note = (milestoneInputs[id] ?? "").trim();
    if (!note) return;
    setError("");
    try {
      await apiRequest(`/outcomes/${encodeURIComponent(id)}/milestones`, {
        method: "POST",
        body: JSON.stringify({ note }),
      });
      setMilestoneInputs((prev) => ({ ...prev, [id]: "" }));
      setSaved("Milestone added.");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to add milestone.");
    }
  };

  const handleToggleConsent = async (id: string, nextConsent: boolean) => {
    setError("");
    try {
      await apiRequest("/outcomes/consent", {
        method: "POST",
        body: JSON.stringify({
          outcome_id: id,
          consent_research: nextConsent,
        }),
      });
      setSaved(
        nextConsent
          ? "Opted outcome into anonymized cohort research (n >= 30 gated)."
          : "Revoked research consent for this outcome.",
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update consent.");
    }
  };

  const handleGlobalResearchConsent = async (nextConsent: boolean) => {
    setError("");
    try {
      await apiRequest("/outcomes/consent", {
        method: "POST",
        body: JSON.stringify({
          consent_research: nextConsent,
          apply_to_all: true,
        }),
      });
      setGlobalResearchConsent(nextConsent);
      setSaved(
        nextConsent
          ? "Enabled anonymized cohort research opt-in across outcomes."
          : "Revoked anonymized cohort research consent.",
      );
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update research consent.");
    }
  };

  const handleArchiveToggle = async (id: string, archive: boolean) => {
    setError("");
    try {
      await apiRequest(`/outcomes/${encodeURIComponent(id)}`, {
        method: "PATCH",
        body: JSON.stringify({ is_archived: archive }),
      });
      setSaved(archive ? "Outcome archived." : "Outcome restored.");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update archive state.");
    }
  };

  const handleDelete = async (id: string) => {
    setError("");
    try {
      await apiRequest(`/outcomes/${encodeURIComponent(id)}`, {
        method: "DELETE",
      });
      setSaved("Outcome deleted.");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to delete outcome.");
    }
  };

  const activeCount = records.filter((r) => !r.is_archived).length;
  const interviewsCount = records.filter((r) =>
    ["screen", "interview", "offer", "hired"].includes((r.status || "").toLowerCase()),
  ).length;
  const optedInCount = records.filter((r) => r.consent_research).length;

  return (
    <>
      <div className="page-head">
        <div>
          <span className="eyebrow">APPLICATION OUTCOMES</span>
          <h1>Track applications, milestones, and consent.</h1>
          <p>
            Manage your real job-search progression privately. Anonymized cohort
            calibration requires explicit opt-in and activates only when at
            least 30 unique opted-in candidates exist.
          </p>
        </div>
        <button
          className="btn btn-primary"
          type="button"
          onClick={() => setFormOpen((v) => !v)}
        >
          <Plus size={14} /> {formOpen ? "Close form" : "Add outcome"}
        </button>
      </div>

      <div className="screen-metrics">
        <Metric
          label="TRACKED APPLICATIONS"
          value={records.length}
          detail={`${activeCount} active`}
          accent="teal"
        />
        <Metric
          label="INTERVIEW STAGES"
          value={interviewsCount}
          detail="Screen, interview, offer, or hired"
          accent="blue"
        />
        <Metric
          label="RESEARCH OPT-INS"
          value={optedInCount}
          detail="Strictly opt-in (n >= 30 cohort gated)"
          accent="purple"
        />
        <Metric
          label="FOLLOW-UPS DUE"
          value={reminders.length}
          detail="Applications awaiting status update"
          accent="amber"
        />
      </div>

      {saved && (
        <p className="form-success inline-status" role="status">
          <Check size={14} /> {saved}
        </p>
      )}
      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}

      {reminders.length > 0 && (
        <GlassEffect style={{ padding: "0.95rem 1.15rem", marginBottom: "0.9rem" }}>
          <span className="eyebrow">DUE APPLICATION FOLLOW-UPS</span>
          <ul style={{ margin: "0.45rem 0 0", paddingLeft: "1.1rem" }}>
            {reminders.map((rem, idx) => (
              <li key={rem.outcome_id ?? rem.id ?? idx}>
                {rem.target_role ?? "Role"} at {rem.company ?? "Company"} ({rem.status ?? "applied"})
                {rem.days_since_update != null ? ` — ${rem.days_since_update}d since last update` : ""}
              </li>
            ))}
          </ul>
        </GlassEffect>
      )}

      {formOpen && (
        <GlassEffect className="outcome-form-card" style={{ marginBottom: "1rem" }}>
          <div className="panel-heading">
            <div>
              <span className="eyebrow">NEW APPLICATION UPDATE</span>
              <h2>Record an application outcome</h2>
            </div>
          </div>
          <form className="outcome-form" onSubmit={(e) => void handleCreate(e)}>
            <label>
              Target role
              <input name="target_role" placeholder="Senior Platform Engineer" required />
            </label>
            <label>
              Company
              <input name="company" placeholder="Company name" required />
            </label>
            <label>
              Application date
              <input
                name="application_date"
                type="date"
                defaultValue={new Date().toISOString().slice(0, 10)}
              />
            </label>
            <label>
              Status
              <select name="status" defaultValue="applied">
                {OUTCOME_STATUSES.map((st) => (
                  <option key={st} value={st}>
                    {st.replace("_", " ")}
                  </option>
                ))}
              </select>
            </label>
            <label style={{ gridColumn: "1 / -1" }}>
              Notes (encrypted at rest)
              <input name="note" placeholder="Recruiter screen scheduled, portfolio review notes…" />
            </label>
            <label
              style={{
                gridColumn: "1 / -1",
                display: "flex",
                gap: "0.55rem",
                alignItems: "center",
              }}
            >
              <input type="checkbox" name="consent_research" />
              <span>
                Opt in to anonymized cohort research calibration (strictly optional, revocable anytime)
              </span>
            </label>
            <div>
              <button className="btn btn-primary" type="submit">
                Save outcome
              </button>
            </div>
          </form>
        </GlassEffect>
      )}

      <GlassEffect style={{ padding: "1rem", marginBottom: "1rem" }}>
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            gap: "0.75rem",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div style={{ display: "flex", gap: "0.65rem", flexWrap: "wrap", alignItems: "center" }}>
            <input
              type="search"
              placeholder="Search role or company…"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />
            <select
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
            >
              <option value="">All statuses</option>
              {OUTCOME_STATUSES.map((st) => (
                <option key={st} value={st}>
                  {st.replace("_", " ")}
                </option>
              ))}
            </select>
            <label className="chip" style={{ display: "inline-flex", gap: "0.4rem", alignItems: "center", cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={showArchived}
                onChange={(e) => setShowArchived(e.target.checked)}
              />
              <span>Show archived</span>
            </label>
          </div>
          <label className="chip" style={{ display: "inline-flex", gap: "0.4rem", alignItems: "center", cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={globalResearchConsent}
              onChange={(e) => void handleGlobalResearchConsent(e.target.checked)}
            />
            <span>Research consent opt-in (all outcomes)</span>
          </label>
        </div>
      </GlassEffect>

      {loading ? (
        <GlassEffect style={{ padding: "1.25rem" }}>
          <p className="panel-caption">Loading outcome timeline…</p>
        </GlassEffect>
      ) : records.length === 0 ? (
        <GlassEffect style={{ padding: "1.5rem" }}>
          <span className="eyebrow">EMPTY TIMELINE</span>
          <h2>No application outcomes recorded yet</h2>
          <p className="panel-caption">
            Use &ldquo;Add outcome&rdquo; above to log saved roles, applications,
            interviews, and milestones.
          </p>
        </GlassEffect>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: "0.9rem" }}>
          {records.map((item) => (
            <GlassEffect key={item.id} style={{ padding: "1.1rem" }}>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  flexWrap: "wrap",
                  gap: "0.75rem",
                  alignItems: "flex-start",
                }}
              >
                <div>
                  <span className="eyebrow">
                    {item.company} ·{" "}
                    {item.application_date ? item.application_date.slice(0, 10) : "Recent"}
                    {item.predicted_readiness != null
                      ? ` · Indicative fit ${item.predicted_readiness}%`
                      : ""}
                  </span>
                  <h3 style={{ margin: "0.2rem 0" }}>{item.target_role}</h3>
                  {(item.note || item.comment) && (
                    <p style={{ margin: "0.25rem 0", opacity: 0.85 }}>
                      {item.note || item.comment}
                    </p>
                  )}
                </div>
                <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
                  <select
                    aria-label={`Status for ${item.target_role}`}
                    value={(item.status || "applied").toLowerCase()}
                    onChange={(e) => void handleStatusChange(item.id, e.target.value)}
                  >
                    {OUTCOME_STATUSES.map((st) => (
                      <option key={st} value={st}>
                        {st.replace("_", " ")}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() =>
                      void handleToggleConsent(item.id, !item.consent_research)
                    }
                  >
                    {item.consent_research ? "Research opted-in" : "Private (no research)"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => void handleArchiveToggle(item.id, !item.is_archived)}
                    title={item.is_archived ? "Unarchive" : "Archive"}
                  >
                    <Archive size={13} /> {item.is_archived ? "Restore" : "Archive"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-ghost danger-link"
                    onClick={() => void handleDelete(item.id)}
                  >
                    <Trash2 size={13} /> Delete
                  </button>
                </div>
              </div>

              {item.milestones && item.milestones.length > 0 && (
                <ul style={{ margin: "0.65rem 0", paddingLeft: "1.1rem", opacity: 0.85 }}>
                  {item.milestones.map((m, idx) => (
                    <li key={`${item.id}-m-${idx}`}>
                      <small>
                        {m.status ? `[${m.status}] ` : ""}
                        {m.note}
                        {m.at ? ` (${m.at.slice(0, 10)})` : ""}
                      </small>
                    </li>
                  ))}
                </ul>
              )}

              <div
                style={{
                  display: "flex",
                  gap: "0.5rem",
                  marginTop: "0.65rem",
                  flexWrap: "wrap",
                }}
              >
                <input
                  style={{ flex: "1 1 240px" }}
                  placeholder="Add milestone note (e.g., Technical round completed)"
                  value={milestoneInputs[item.id] ?? ""}
                  onChange={(e) =>
                    setMilestoneInputs((prev) => ({
                      ...prev,
                      [item.id]: e.target.value,
                    }))
                  }
                />
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => void handleAddMilestone(item.id)}
                  disabled={!(milestoneInputs[item.id] ?? "").trim()}
                >
                  Add milestone
                </button>
              </div>
            </GlassEffect>
          ))}
        </div>
      )}
    </>
  );
}

const CONSENT_ITEMS = [
  {
    key: "research_outcomes",
    label: "Anonymized outcome cohort research",
    detail: "Strict opt-in; aggregate analysis activates only at n >= 30 unique candidates.",
  },
  {
    key: "recruiter_sharing",
    label: "Enable recruiter consent shares",
    detail: "Turning this off revokes all active time-limited recruiter shares.",
  },
  {
    key: "optional_ai_processing",
    label: "Optional local Ollama phrasing enrichment",
    detail: "Never required; falls back cleanly to deterministic template grounding.",
  },
  {
    key: "product_analytics",
    label: "Pseudonymized feature telemetry",
    detail: "Optional workflow timing metrics inside your workspace.",
  },
] as const;

export function SettingsGovernancePanels() {
  const [consents, setConsents] = useState<Record<string, boolean>>({});
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [includeRawResume, setIncludeRawResume] = useState(false);
  const [confirmPhrase, setConfirmPhrase] = useState("");
  const [statusMessage, setStatusMessage] = useState("");
  const [errorMessage, setErrorMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const loadConsents = useCallback(async () => {
    try {
      const res = await apiRequest<{ consents?: Record<string, boolean> }>(
        "/settings/consents",
      );
      setConsents(res?.consents ?? {});
    } catch {
      // Initial load failure will surface when modified.
    }
  }, []);

  useEffect(() => {
    void loadConsents();
  }, [loadConsents]);

  const toggleConsent = async (key: string) => {
    const next = { ...consents, [key]: !consents[key] };
    setConsents(next);
    setErrorMessage("");
    setStatusMessage("");
    try {
      const updated = await apiRequest<{ consents?: Record<string, boolean> }>(
        "/settings/consents",
        {
          method: "PATCH",
          body: JSON.stringify({ consents: { [key]: Boolean(next[key]) } }),
        },
      );
      if (updated?.consents) setConsents(updated.consents);
      setStatusMessage("Privacy consent preferences updated.");
    } catch (err) {
      setConsents(consents);
      setErrorMessage(
        err instanceof Error ? err.message : "Failed to save consent settings.",
      );
    }
  };

  const handlePasswordChange = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!currentPassword || newPassword.length < 8) return;
    setBusy(true);
    setErrorMessage("");
    setStatusMessage("");
    try {
      await apiRequest("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      setCurrentPassword("");
      setNewPassword("");
      setStatusMessage("Password changed successfully.");
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Failed to change password.",
      );
    } finally {
      setBusy(false);
    }
  };

  const handleExport = async () => {
    setBusy(true);
    setErrorMessage("");
    setStatusMessage("");
    try {
      const qs = includeRawResume ? "?include_raw_resume=true" : "";
      const payload = await apiRequest<Record<string, unknown>>(
        `/settings/export${qs}`,
      );
      const blob = new Blob([JSON.stringify(payload, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "skillora_user_export.json";
      link.click();
      URL.revokeObjectURL(url);
      setStatusMessage("Exported personal career data bundle (JSON).");
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Failed to export account data.",
      );
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteAccount = async () => {
    if (confirmPhrase.trim() !== "DELETE") return;
    setBusy(true);
    setErrorMessage("");
    try {
      await apiRequest("/auth/me", {
        method: "DELETE",
        body: JSON.stringify({ confirm_phrase: "DELETE" }),
      });
      clearDemoSession();
      setAccessToken(undefined);
      useUiStore.getState().setRole(null);
      window.location.assign("/");
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Account deletion failed.",
      );
      setBusy(false);
    }
  };

  return (
    <>
      {statusMessage && (
        <p className="form-success inline-status" role="status">
          <Check size={14} /> {statusMessage}
        </p>
      )}
      {errorMessage && (
        <p className="inline-error" role="alert">
          {errorMessage}
        </p>
      )}
      <div className="settings-grid" style={{ marginTop: "1rem" }}>
        <GlassEffect className="settings-card">
          <span className="eyebrow">INDEPENDENT PRIVACY CONSENTS</span>
          <h2>Opt-in data permissions</h2>
          <p className="panel-caption">
            All optional data uses default to OFF and can be revoked anytime.
          </p>
          {CONSENT_ITEMS.map((item) => (
            <label className="preference-row" key={item.key}>
              <span>
                {item.label}
                <small>{item.detail}</small>
              </span>
              <input
                type="checkbox"
                checked={Boolean(consents[item.key])}
                onChange={() => void toggleConsent(item.key)}
              />
            </label>
          ))}
        </GlassEffect>

        <GlassEffect className="settings-card">
          <span className="eyebrow">PASSWORD & CREDENTIAL ROTATION</span>
          <h2>Change account password</h2>
          <form
            onSubmit={(e) => void handlePasswordChange(e)}
            style={{ display: "flex", flexDirection: "column", gap: "0.7rem" }}
          >
            <label>
              Current password
              <input
                type="password"
                required
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
              />
            </label>
            <label>
              New password (min 8 chars)
              <input
                type="password"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
              />
            </label>
            <div>
              <button
                type="submit"
                className="btn btn-ghost"
                disabled={busy || !currentPassword || newPassword.length < 8}
              >
                <KeyRound size={14} /> Update password
              </button>
            </div>
          </form>
        </GlassEffect>

        <GlassEffect className="settings-card">
          <span className="eyebrow">DATA PORTABILITY</span>
          <h2>Export career bundle</h2>
          <p className="panel-caption">
            Downloads your profile, skills, analyses, roadmaps, outcomes, and
            consents. Raw resume text is excluded unless opted in below.
          </p>
          <label
            className="preference-row"
            style={{ marginBottom: "0.8rem" }}
          >
            <span>Include raw uploaded resume text</span>
            <input
              type="checkbox"
              checked={includeRawResume}
              onChange={(e) => setIncludeRawResume(e.target.checked)}
            />
          </label>
          <button
            type="button"
            className="btn btn-primary"
            disabled={busy}
            onClick={() => void handleExport()}
          >
            <Download size={14} /> Download JSON export
          </button>
        </GlassEffect>

        <GlassEffect className="settings-card danger-zone">
          <span className="eyebrow">PERMANENT ACCOUNT DELETION</span>
          <h2>Delete account & career data</h2>
          <p>
            Erases uploaded encrypted resume files, profile, analyses,
            roadmaps, outcomes, shares, and revokes all tokens/keys. Immutable
            anonymized security audit entries are retained cleanly. Type{" "}
            <code>DELETE</code> to confirm.
          </p>
          <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap", alignItems: "center" }}>
            <input
              placeholder="Type DELETE to confirm"
              value={confirmPhrase}
              onChange={(e) => setConfirmPhrase(e.target.value)}
              style={{ maxWidth: "210px" }}
            />
            <button
              type="button"
              className="btn btn-ghost danger-link"
              disabled={busy || confirmPhrase.trim() !== "DELETE"}
              onClick={() => void handleDeleteAccount()}
            >
              <Trash2 size={14} /> Delete account permanently
            </button>
          </div>
        </GlassEffect>
      </div>
    </>
  );
}

type AdminMetricsPayload = {
  rls_scope?: string;
  ingestion?: {
    public_jobs?: number;
    tenant_jobs?: number;
    total_jobs?: number;
    job_requirements?: number;
    market_trends?: number;
  };
  agent_runs?: {
    total?: number;
    failed?: number;
    completed?: number;
  };
  governance?: {
    audit_events_visible?: number;
    notifications_visible?: number;
    taxonomy_size?: number;
  };
};

type AdminHealthPayload = {
  status?: string;
  detail?: string;
  components?: Record<
    string,
    { status?: string; mode?: string; cipher?: string; model?: string; count?: number }
  >;
};

type AdminAnalyticsPayload = {
  sample_size?: number;
  unique_opted_in_candidates?: number;
  minimum_cohort_size?: number;
  status?: string;
  readiness_outcome_correlation?: number | null;
  proficiency_estimate_mae?: number | null;
};

export function AdminGovernanceScreen() {
  const role = useUiStore((state) => state.role);
  const allowed = role === "admin";
  const [health, setHealth] = useState<AdminHealthPayload | null>(null);
  const [metrics, setMetrics] = useState<AdminMetricsPayload | null>(null);
  const [runs, setRuns] = useState<Array<Record<string, unknown>>>([]);
  const [audit, setAudit] = useState<Array<Record<string, unknown>>>([]);
  const [users, setUsers] = useState<Array<Record<string, unknown>>>([]);
  const [tenants, setTenants] = useState<Array<Record<string, unknown>>>([]);
  const [analytics, setAnalytics] = useState<AdminAnalyticsPayload | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const loadAll = useCallback(async () => {
    if (!allowed) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [h, m, r, a, u, t, an] = await Promise.all([
        apiRequest<AdminHealthPayload>("/admin/health/ready"),
        apiRequest<AdminMetricsPayload>("/admin/metrics"),
        apiRequest<Array<Record<string, unknown>>>("/admin/agents/runs"),
        apiRequest<Array<Record<string, unknown>>>("/admin/audit"),
        apiRequest<Array<Record<string, unknown>>>("/admin/users"),
        apiRequest<Array<Record<string, unknown>>>("/admin/tenants"),
        apiRequest<AdminAnalyticsPayload>("/admin/outcomes/analytics"),
      ]);
      setHealth(h);
      setMetrics(m);
      setRuns(Array.isArray(r) ? r : []);
      setAudit(Array.isArray(a) ? a : []);
      setUsers(Array.isArray(u) ? u : []);
      setTenants(Array.isArray(t) ? t : []);
      setAnalytics(an);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load admin telemetry.",
      );
    } finally {
      setLoading(false);
    }
  }, [allowed]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  if (!allowed) {
    return (
      <GlassEffect className="guard-panel" style={{ padding: "1.5rem" }}>
        <Lock size={22} />
        <span className="eyebrow">ACCESS CONTROL · 403</span>
        <h1>Administrator role required</h1>
        <p>
          Admin telemetry, masked account inspection, and cohort calibration
          metrics require the admin role.
        </p>
      </GlassEffect>
    );
  }

  const uniqueCohort = Number(analytics?.unique_opted_in_candidates ?? 0);
  const minCohort = Number(analytics?.minimum_cohort_size ?? 30);

  return (
    <>
      <div className="page-head">
        <div>
          <span className="eyebrow">TRUTHFUL ADMIN TELEMETRY</span>
          <h1>Platform health, crypto governance & cohort gate.</h1>
          <p>
            Operational metrics reflect real PostgreSQL counts within RLS
            scope. User emails remain masked and cohort analytics stay
            withheld until at least {minCohort} unique opted-in candidates report
            outcomes.
          </p>
        </div>
        <button type="button" className="btn btn-ghost" onClick={() => void loadAll()}>
          <Shield size={14} /> Refresh telemetry
        </button>
      </div>

      {error && (
        <p className="inline-error" role="alert">
          {error}
        </p>
      )}

      <div className="screen-metrics">
        <Metric
          label="SERVICE HEALTH"
          value={(health?.status ?? (loading ? "…" : "—")).toUpperCase()}
          detail={health?.detail ?? "Checking readiness"}
          accent="teal"
        />
        <Metric
          label="INGESTED JOBS"
          value={metrics?.ingestion?.total_jobs ?? "—"}
          detail={`${metrics?.ingestion?.market_trends ?? 0} market trend rows`}
          accent="blue"
        />
        <Metric
          label="AGENT RUNS"
          value={metrics?.agent_runs?.total ?? runs.length}
          detail={`${metrics?.agent_runs?.failed ?? 0} failed · ${metrics?.agent_runs?.completed ?? 0} completed`}
          accent="purple"
        />
        <Metric
          label="AUDIT & TENANTS"
          value={`${audit.length} / ${tenants.length}`}
          detail={`Scope: ${metrics?.rls_scope ?? "rls_enforced"}`}
          accent="amber"
        />
      </div>

      <div className="admin-grid">
        <GlassEffect className="admin-table">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">RUNTIME COMPONENTS</span>
              <h2>Subsystems & encryption checks</h2>
            </div>
            <span className="illustrative-tag">
              {apiMode === "mock" ? "MOCK SNAPSHOT" : "LIVE POSTGRESQL"}
            </span>
          </div>
          {health?.components ? (
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: "0.65rem", marginBottom: "1rem" }}>
              {Object.entries(health.components).map(([name, info]) => (
                <div
                  key={name}
                  style={{
                    padding: "0.65rem",
                    borderRadius: "10px",
                    border: "1px solid rgba(255,255,255,0.08)",
                  }}
                >
                  <strong style={{ display: "block" }}>{name.toUpperCase()}</strong>
                  <small style={{ opacity: 0.8 }}>
                    {info.status ?? "unknown"}
                    {info.model ? ` · ${info.model}` : ""}
                    {info.cipher ? ` · ${info.cipher}` : ""}
                  </small>
                </div>
              ))}
            </div>
          ) : null}

          <span className="eyebrow">TENANT ACCOUNTS (MASKED PII)</span>
          <div className="admin-table-head" style={{ marginTop: "0.4rem" }}>
            <span>USER</span>
            <span>ROLE</span>
            <span>STATUS</span>
          </div>
          {users.length ? (
            users.slice(0, 10).map((u, idx) => (
              <div className="admin-table-row" key={String(u.id ?? idx)}>
                <code>{String(u.email_masked ?? u.email ?? u.id ?? "—")}</code>
                <span>{String(u.role ?? "candidate")}</span>
                <span>{String(u.status ?? (u.is_active === false ? "Deleted" : "Active"))}</span>
              </div>
            ))
          ) : (
            <p className="panel-caption">No users returned in active RLS scope.</p>
          )}
        </GlassEffect>

        <div className="admin-side">
          <GlassEffect className="analytics-sample">
            <span className="eyebrow">COHORT RESEARCH GATE (n &gt;= {minCohort})</span>
            <h2>Unique opted-in candidates</h2>
            <div>
              <strong>
                {uniqueCohort} / {minCohort}
              </strong>
              <span>
                {uniqueCohort < minCohort
                  ? `Blocked cleanly until ${minCohort - uniqueCohort} more unique opted-in candidates report.`
                  : "Cohort threshold met; aggregate metrics enabled."}
              </span>
            </div>
            {uniqueCohort >= minCohort && analytics?.readiness_outcome_correlation != null && (
              <p className="panel-caption">
                Readiness correlation: {analytics.readiness_outcome_correlation}
              </p>
            )}
          </GlassEffect>

          <GlassEffect className="admin-health" style={{ marginTop: "0.9rem" }}>
            <span className="eyebrow">RECENT AUDIT TRAIL</span>
            {audit.slice(0, 6).map((ev, idx) => (
              <div className="health-row" key={`${String(ev.action ?? ev.event)}-${idx}`}>
                <span>
                  <code>{String(ev.action ?? ev.event ?? "event")}</code>
                  <small>{String(ev.created_at ?? ev.time ?? "")}</small>
                </span>
              </div>
            ))}
          </GlassEffect>
        </div>
      </div>
      <Phase6AdminPanels />
    </>
  );
}
