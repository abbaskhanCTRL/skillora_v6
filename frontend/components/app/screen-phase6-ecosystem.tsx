"use client";

import { useCallback, useEffect, useState } from "react";
import {
  BookOpen,
  Check,
  Code2,
  Copy,
  Download,
  ExternalLink,
  KeyRound,
  Link2,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
  Webhook,
} from "lucide-react";
import { GlassEffect } from "@/components/ui/glass-effect";
import { FeedbackWidget, Metric, PageHeading } from "@/components/app/screen-shared";
import { apiMode } from "@/lib/api";
import {
  addUserLearningResource,
  confirmPortfolioArtifact,
  createIntegrationToken,
  createPassportShare,
  createWebhook,
  dispatchWebhookTest,
  exportUserBundle,
  fetchAdminFeedbackBacklog,
  fetchAdminOutcomeLearning,
  fetchAdminUsageAnalytics,
  fetchIntegrationCatalog,
  fetchIntegrationTokens,
  fetchLearningResources,
  fetchPassportShares,
  fetchPortfolioArtifacts,
  fetchWebhooks,
  importUserBundle,
  recordProductAnalyticsEvent,
  revokeIntegrationToken,
  revokePassportShare,
  rotateWebhookSecret,
  submitPortfolioArtifact,
  triageAdminFeedback,
  updateLearningResourceProgress,
  verifyLearningResourceLink,
  verifyPassportIntegrity,
  type IntegrationCatalogItem,
  type IntegrationTokenItem,
  type LearningResourceItem,
  type PassportShareItem,
  type PortfolioArtifactItem,
  type WebhookEndpointItem,
} from "@/lib/phase6-api";

export function LearningResourcesScreen() {
  const [resources, setResources] = useState<LearningResourceItem[]>([]);
  const [skillFilter, setSkillFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [title, setTitle] = useState("");
  const [url, setUrl] = useState("");
  const [skillName, setSkillName] = useState("Python");
  const [saving, setSaving] = useState(false);

  const loadResources = useCallback(async (filter = "") => {
    if (apiMode === "mock") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const res = await fetchLearningResources(filter.trim() || undefined);
      setResources(res.resources ?? []);
      void recordProductAnalyticsEvent({ feature: "resources", action: "viewed" }).catch(() => {});
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load learning resources.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadResources("");
  }, [loadResources]);

  const handleAddUserResource = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !url.trim() || !skillName.trim()) return;
    setSaving(true);
    setError("");
    try {
      await addUserLearningResource({
        title: title.trim(),
        url: url.trim(),
        skill_name: skillName.trim(),
        difficulty: "intermediate",
        resource_type: "documentation",
      });
      setTitle("");
      setUrl("");
      setStatusMsg("Added user learning resource to catalog.");
      await loadResources(skillFilter);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add learning resource.");
    } finally {
      setSaving(false);
    }
  };

  const handleVerifyLink = async (id: string) => {
    setError("");
    try {
      const res = await verifyLearningResourceLink(id);
      setStatusMsg(`Link status: ${res.link_status}${res.status_code ? ` (HTTP ${res.status_code})` : ""}.`);
      await loadResources(skillFilter);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Link check failed.");
    }
  };

  const handleProgress = async (id: string, status: string) => {
    setError("");
    try {
      await updateLearningResourceProgress(id, { status });
      setStatusMsg(`Updated progress to ${status}.`);
      await loadResources(skillFilter);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save resource progress.");
    }
  };

  return (
    <>
      <PageHeading
        title="Curated learning ecosystem."
        eyebrow="FREE & VERIFIED RESOURCES"
        description="Explore verified zero-cost documentation and open courses matched to skills, add personal bookmarks, and track study progress."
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

      <div style={{ display: "grid", gap: "1rem" }}>
        <GlassEffect style={{ padding: "1.25rem" }}>
          <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap", alignItems: "center" }}>
            <input
              style={{ flex: "1 1 220px", minHeight: 44 }}
              placeholder="Filter by skill (e.g. Python, Docker, FastAPI)…"
              value={skillFilter}
              onChange={(e) => setSkillFilter(e.target.value)}
            />
            <button
              type="button"
              className="btn btn-primary"
              style={{ minHeight: 44 }}
              onClick={() => void loadResources(skillFilter)}
            >
              Filter resources
            </button>
          </div>
        </GlassEffect>

        <GlassEffect style={{ padding: "1.25rem" }}>
          <span className="eyebrow">ADD PERSONAL RESOURCE</span>
          <form onSubmit={handleAddUserResource} style={{ display: "flex", gap: "0.55rem", flexWrap: "wrap", marginTop: "0.6rem" }}>
            <input
              style={{ flex: "1 1 190px", minHeight: 44 }}
              placeholder="Title (e.g. FastAPI Docs)"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
            <input
              style={{ flex: "1 1 230px", minHeight: 44 }}
              placeholder="https://…"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
            />
            <input
              style={{ flex: "0 1 140px", minHeight: 44 }}
              placeholder="Skill"
              value={skillName}
              onChange={(e) => setSkillName(e.target.value)}
            />
            <button type="submit" className="btn btn-primary" style={{ minHeight: 44 }} disabled={saving}>
              <Plus size={14} /> Add bookmark
            </button>
          </form>
        </GlassEffect>

        {loading ? (
          <GlassEffect className="live-resource-state" role="status">
            <span className="eyebrow">LOADING RESOURCES</span>
            <p>Fetching verified catalog entries…</p>
          </GlassEffect>
        ) : (
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: "0.85rem" }}>
            {resources.map((res) => (
              <GlassEffect key={res.id} style={{ padding: "1.1rem", display: "grid", gap: "0.55rem" }}>
                <div style={{ display: "flex", justifyContent: "space-between", gap: "0.5rem" }}>
                  <strong>
                    <BookOpen size={14} style={{ marginRight: "0.35rem" }} />
                    {res.title}
                  </strong>
                  <span className={`chip ${res.link_status === "verified" ? "active" : ""}`}>
                    {res.link_status}
                  </span>
                </div>
                <small style={{ opacity: 0.8 }}>
                  {res.provider} · {res.skill_name} · {res.difficulty} · {res.is_free ? "Free" : "External"}
                </small>
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem", marginTop: "0.25rem" }}>
                  <a
                    href={res.url}
                    target="_blank"
                    rel="noreferrer"
                    className="btn btn-ghost"
                    style={{ minHeight: 44 }}
                  >
                    <ExternalLink size={13} /> Open link
                  </a>
                  <button
                    type="button"
                    className="btn btn-ghost"
                    style={{ minHeight: 44 }}
                    onClick={() => void handleVerifyLink(res.id)}
                  >
                    <Link2 size={13} /> Check link
                  </button>
                  <button
                    type="button"
                    className={`btn ${res.user_progress_status === "completed" ? "btn-primary" : "btn-ghost"}`}
                    style={{ minHeight: 44 }}
                    onClick={() =>
                      void handleProgress(res.id, res.user_progress_status === "completed" ? "in_progress" : "completed")
                    }
                  >
                    <Check size={13} /> {res.user_progress_status || "Mark completed"}
                  </button>
                </div>
              </GlassEffect>
            ))}
          </div>
        )}
        <FeedbackWidget targetType="resource" />
      </div>
    </>
  );
}

function extractSkillLabel(item: unknown): string {
  if (typeof item === "string") return item;
  if (item && typeof item === "object") {
    const obj = item as Record<string, unknown>;
    if (typeof obj.skill_name === "string") return obj.skill_name;
    if (typeof obj.canonical_skill_id === "string") return obj.canonical_skill_id;
  }
  return "";
}

export function PortfolioIntelligenceScreen() {
  const [artifacts, setArtifacts] = useState<PortfolioArtifactItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [title, setTitle] = useState("");
  const [repo, setRepo] = useState("");
  const [summaryText, setSummaryText] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadArtifacts = useCallback(async () => {
    if (apiMode === "mock") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const res = await fetchPortfolioArtifacts();
      setArtifacts(res.artifacts ?? []);
      void recordProductAnalyticsEvent({ feature: "portfolio", action: "viewed" }).catch(() => {});
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load portfolio artifacts.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadArtifacts();
  }, [loadArtifacts]);

  const handleSubmitArtifact = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim() && !repo.trim()) return;
    setSubmitting(true);
    setError("");
    try {
      await submitPortfolioArtifact({
        source_type: repo.includes("/") ? "github_repo" : "project_summary",
        title: title.trim() || repo.trim(),
        repo: repo.includes("/") ? repo.trim() : undefined,
        summary_text: summaryText.trim() || undefined,
        fetch_remote: false,
      });
      setTitle("");
      setRepo("");
      setSummaryText("");
      setStatusMsg("Artifact analyzed for candidate review. Confirm authorship below before sharing.");
      await loadArtifacts();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not analyze portfolio artifact.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirm = async (art: PortfolioArtifactItem) => {
    setError("");
    try {
      await confirmPortfolioArtifact(art.id, {
        confirmed_skills: art.inferred_skills.map((s) => s.skill_name),
        contribution_role: art.contribution_role || "Author",
        shared_with_recruiters: true,
      });
      setStatusMsg(`Confirmed "${art.title}" for Verifiable Passport v2.`);
      await loadArtifacts();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Confirmation failed.");
    }
  };

  return (
    <>
      <PageHeading
        title="Portfolio & GitHub artifact intelligence."
        eyebrow="CANDIDATE-CONFIRMED EVIDENCE"
        description="Inspect inferred skills from public repositories and project write-ups. Nothing is counted as verified or shared until you confirm your contribution."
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

      <div style={{ display: "grid", gap: "1rem" }}>
        <GlassEffect style={{ padding: "1.25rem" }}>
          <span className="eyebrow">ANALYZE PROJECT OR PUBLIC REPO</span>
          <form onSubmit={handleSubmitArtifact} style={{ display: "grid", gap: "0.65rem", marginTop: "0.65rem" }}>
            <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
              <input
                style={{ flex: "1 1 220px", minHeight: 44 }}
                placeholder="Project title"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
              <input
                style={{ flex: "1 1 220px", minHeight: 44 }}
                placeholder="Optional GitHub owner/repo"
                value={repo}
                onChange={(e) => setRepo(e.target.value)}
              />
            </div>
            <textarea
              rows={3}
              placeholder="Describe architecture, stack (Python, FastAPI, PostgreSQL, Docker…), and your concrete contribution…"
              value={summaryText}
              onChange={(e) => setSummaryText(e.target.value)}
            />
            <button type="submit" className="btn btn-primary" style={{ minHeight: 44, justifySelf: "start" }} disabled={submitting}>
              <Code2 size={14} /> Analyze artifact
            </button>
          </form>
        </GlassEffect>

        {loading ? (
          <GlassEffect className="live-resource-state" role="status">
            <span className="eyebrow">LOADING ARTIFACTS</span>
            <p>Fetching portfolio records…</p>
          </GlassEffect>
        ) : (
          <div style={{ display: "grid", gap: "0.85rem" }}>
            {artifacts.map((art) => (
              <GlassEffect key={art.id} style={{ padding: "1.1rem", display: "grid", gap: "0.5rem" }}>
                <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem" }}>
                  <strong>{art.title}</strong>
                  <span className={`chip ${art.user_confirmed_contribution ? "active" : ""}`}>
                    {art.user_confirmed_contribution ? "Confirmed & Passport Ready" : "Unconfirmed Draft"}
                  </span>
                </div>
                {art.documentation_excerpt && <p style={{ fontSize: "0.86rem", opacity: 0.85, margin: 0 }}>{art.documentation_excerpt}</p>}
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
                  {(art.inferred_skills || []).map((s, idx) => {
                    const name = extractSkillLabel(s);
                    return (
                      <span className="chip" key={`${art.id}-inf-${idx}-${name}`}>
                        inferred: {name}
                      </span>
                    );
                  })}
                  {(art.confirmed_skills || []).map((cs, idx) => {
                    const name = extractSkillLabel(cs);
                    return (
                      <span className="chip active" key={`${art.id}-conf-${idx}-${name}`}>
                        confirmed: {name}
                      </span>
                    );
                  })}
                </div>
                {!art.user_confirmed_contribution && (
                  <button
                    type="button"
                    className="btn btn-primary"
                    style={{ minHeight: 44, justifySelf: "start" }}
                    onClick={() => void handleConfirm(art)}
                  >
                    <ShieldCheck size={14} /> Confirm authorship & include in Passport
                  </button>
                )}
              </GlassEffect>
            ))}
          </div>
        )}
        <FeedbackWidget targetType="portfolio" />
      </div>
    </>
  );
}

export function IntegrationsPlatformScreen() {
  const [catalog, setCatalog] = useState<IntegrationCatalogItem[]>([]);
  const [tokens, setTokens] = useState<IntegrationTokenItem[]>([]);
  const [endpoints, setEndpoints] = useState<WebhookEndpointItem[]>([]);
  const [deliveries, setDeliveries] = useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [tokLabel, setTokLabel] = useState("");
  const [tokSecret, setTokSecret] = useState("");
  const [importSkill, setImportSkill] = useState("");
  const [hookUrl, setHookUrl] = useState("");
  const [latestSecret, setLatestSecret] = useState("");

  const loadAll = useCallback(async () => {
    if (apiMode === "mock") {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [c, t, w] = await Promise.all([fetchIntegrationCatalog(), fetchIntegrationTokens(), fetchWebhooks()]);
      setCatalog(c.integrations ?? []);
      setTokens(t.tokens ?? []);
      setEndpoints(w.endpoints ?? []);
      setDeliveries(w.deliveries ?? []);
      void recordProductAnalyticsEvent({ feature: "integrations", action: "viewed" }).catch(() => {});
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load integrations.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleSaveToken = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!tokLabel.trim() || !tokSecret.trim()) return;
    setError("");
    try {
      await createIntegrationToken({
        provider: "github_public_api",
        label: tokLabel.trim(),
        token: tokSecret.trim(),
      });
      setTokLabel("");
      setTokSecret("");
      setStatusMsg("Credential encrypted via pgcrypto PGP_SYM and stored.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to store token.");
    }
  };

  const handleImportSkill = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!importSkill.trim()) return;
    setError("");
    try {
      const res = await importUserBundle({ skills: [{ skill_name: importSkill.trim(), proficiency: 75 }] });
      setImportSkill("");
      setStatusMsg(`Imported ${String(res.imported_skills ?? 1)} user-supplied skill (provenance: user_imported).`);
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Import failed.");
    }
  };

  const handleExportBundle = async () => {
    try {
      const bundle = await exportUserBundle();
      const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: "application/json" });
      const href = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = href;
      a.download = "skillora-portable-bundle-v2.json";
      a.click();
      URL.revokeObjectURL(href);
      setStatusMsg("Downloaded portable JSON export (raw resume & secrets excluded).");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
    }
  };

  const handleCreateWebhook = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!hookUrl.trim()) return;
    setError("");
    try {
      const created = await createWebhook({ url: hookUrl.trim(), events: ["passport.exported", "plan.milestone_completed"] });
      setHookUrl("");
      if (created.signing_secret) setLatestSecret(created.signing_secret);
      setStatusMsg("Webhook registered with HMAC-SHA256 signing secret.");
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not register webhook.");
    }
  };

  return (
    <>
      <PageHeading
        title="Open integration platform & webhooks."
        eyebrow="ZERO-COST ECOSYSTEM ADAPTERS"
        description="Manage encrypted external PAT credentials, import/export portable JSON bundles, and configure HMAC-SHA256 signed webhooks."
        action={
          <button type="button" className="btn btn-primary" style={{ minHeight: 44 }} onClick={() => void handleExportBundle()}>
            <Download size={14} /> Export portable bundle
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
      {latestSecret && (
        <GlassEffect style={{ padding: "0.9rem", marginBottom: "1rem" }}>
          <span className="eyebrow">SIGNING SECRET (SHOWN ONCE)</span>
          <code style={{ display: "block", marginTop: "0.35rem", wordBreak: "break-all" }}>{latestSecret}</code>
        </GlassEffect>
      )}

      {loading ? (
        <GlassEffect className="live-resource-state" role="status">
          <span className="eyebrow">LOADING PLATFORM</span>
          <p>Loading adapters, tokens, and webhooks…</p>
        </GlassEffect>
      ) : (
        <div style={{ display: "grid", gap: "1rem" }}>
          <GlassEffect style={{ padding: "1.25rem" }}>
            <span className="eyebrow">SUPPORTED FREE ADAPTERS</span>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(230px, 1fr))", gap: "0.7rem", marginTop: "0.65rem" }}>
              {catalog.map((ad) => (
                <div key={ad.provider} style={{ padding: "0.75rem", borderRadius: "10px", border: "1px solid rgba(255,255,255,0.09)" }}>
                  <strong>{ad.name}</strong>
                  <div style={{ fontSize: "0.8rem", opacity: 0.78, marginTop: "0.2rem" }}>
                    {ad.category} · {ad.cost} · {ad.status}
                  </div>
                </div>
              ))}
            </div>
          </GlassEffect>

          <GlassEffect style={{ padding: "1.25rem" }}>
            <span className="eyebrow">USER-SUPPLIED IMPORT & ENCRYPTED CREDENTIALS</span>
            <form onSubmit={handleImportSkill} style={{ display: "flex", gap: "0.55rem", flexWrap: "wrap", marginTop: "0.65rem" }}>
              <input
                style={{ flex: "1 1 220px", minHeight: 44 }}
                placeholder="Import skill claim (e.g. Terraform)"
                value={importSkill}
                onChange={(e) => setImportSkill(e.target.value)}
              />
              <button type="submit" className="btn btn-primary" style={{ minHeight: 44 }}>
                <Plus size={14} /> Import skill (user_imported)
              </button>
            </form>

            <form onSubmit={handleSaveToken} style={{ display: "flex", gap: "0.55rem", flexWrap: "wrap", marginTop: "0.85rem" }}>
              <input
                style={{ flex: "1 1 180px", minHeight: 44 }}
                placeholder="Credential label"
                value={tokLabel}
                onChange={(e) => setTokLabel(e.target.value)}
              />
              <input
                type="password"
                style={{ flex: "1 1 220px", minHeight: 44 }}
                placeholder="User PAT / token"
                value={tokSecret}
                onChange={(e) => setTokSecret(e.target.value)}
              />
              <button type="submit" className="btn btn-ghost" style={{ minHeight: 44 }}>
                <KeyRound size={14} /> Store encrypted PAT
              </button>
            </form>

            {tokens.length > 0 && (
              <div style={{ display: "grid", gap: "0.45rem", marginTop: "0.75rem" }}>
                {tokens.map((t) => (
                  <div
                    key={t.id}
                    style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "0.55rem 0.75rem", borderRadius: "8px", border: "1px solid rgba(255,255,255,0.08)" }}
                  >
                    <span>
                      <strong>{t.label}</strong> ({t.provider}) {t.masked_preview ? `· ${t.masked_preview}` : ""}
                    </span>
                    {!t.is_revoked ? (
                      <button
                        type="button"
                        className="btn btn-ghost"
                        style={{ minHeight: 44 }}
                        onClick={() => void revokeIntegrationToken(t.id).then(() => loadAll())}
                      >
                        <Trash2 size={13} /> Revoke
                      </button>
                    ) : (
                      <span className="chip">Revoked</span>
                    )}
                  </div>
                ))}
              </div>
            )}
          </GlassEffect>

          <GlassEffect style={{ padding: "1.25rem" }}>
            <span className="eyebrow">SIGNED WEBHOOKS (HMAC-SHA256)</span>
            <form onSubmit={handleCreateWebhook} style={{ display: "flex", gap: "0.55rem", flexWrap: "wrap", marginTop: "0.65rem" }}>
              <input
                style={{ flex: "1 1 260px", minHeight: 44 }}
                placeholder="https://your-webhook.example.com/events"
                value={hookUrl}
                onChange={(e) => setHookUrl(e.target.value)}
              />
              <button type="submit" className="btn btn-primary" style={{ minHeight: 44 }}>
                <Webhook size={14} /> Register endpoint
              </button>
            </form>

            {endpoints.length > 0 && (
              <div style={{ display: "grid", gap: "0.55rem", marginTop: "0.85rem" }}>
                {endpoints.map((ep) => (
                  <div
                    key={ep.id}
                    style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem", padding: "0.75rem", borderRadius: "8px", border: "1px solid rgba(255,255,255,0.09)" }}
                  >
                    <div>
                      <strong>{ep.url}</strong>
                      <div style={{ fontSize: "0.8rem", opacity: 0.78 }}>secret v{ep.secret_version}</div>
                    </div>
                    <div style={{ display: "flex", gap: "0.45rem" }}>
                      <button
                        type="button"
                        className="btn btn-ghost"
                        style={{ minHeight: 44 }}
                        onClick={() =>
                          void dispatchWebhookTest(ep.id, { event_type: "passport.exported", deliver_http: false }).then(() => loadAll())
                        }
                      >
                        Record signed event
                      </button>
                      <button
                        type="button"
                        className="btn btn-ghost"
                        style={{ minHeight: 44 }}
                        onClick={() =>
                          void rotateWebhookSecret(ep.id).then((r) => {
                            setLatestSecret(r.signing_secret);
                            void loadAll();
                          })
                        }
                      >
                        <RefreshCw size={13} /> Rotate secret
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
            {deliveries.length > 0 && (
              <small style={{ display: "block", marginTop: "0.65rem", opacity: 0.78 }}>
                Latest delivery ledger entries: {deliveries.length} signed events recorded.
              </small>
            )}
          </GlassEffect>
        </div>
      )}
    </>
  );
}

export function Phase6PassportExtensions({
  passport,
  selectedSections,
}: {
  passport: Record<string, unknown> | null;
  selectedSections: string[];
}) {
  const [shares, setShares] = useState<PassportShareItem[]>([]);
  const [shareLabel, setShareLabel] = useState("Hiring Panel Review");
  const [verifyMsg, setVerifyMsg] = useState("");
  const [sharesErr, setSharesErr] = useState("");

  const loadShares = useCallback(async () => {
    if (apiMode === "mock") return;
    try {
      const res = await fetchPassportShares();
      setShares(res.shares ?? []);
    } catch {
      /* ignore if passport not yet loaded */
    }
  }, []);

  useEffect(() => {
    void loadShares();
  }, [loadShares]);

  const handleVerifyIntegrity = async () => {
    if (!passport) return;
    setVerifyMsg("Checking HMAC-SHA256 signature…");
    try {
      const res = await verifyPassportIntegrity(passport);
      setVerifyMsg(res.valid ? "Integrity VALID (unmodified Skillora HMAC-SHA256 envelope)." : `Verification failed: ${res.reason ?? "tampered"}`);
    } catch (err) {
      setVerifyMsg(err instanceof Error ? err.message : "Verification error.");
    }
  };

  const handleCreateShare = async () => {
    setSharesErr("");
    try {
      await createPassportShare({
        label: shareLabel.trim() || "Scoped Passport Share",
        included_sections: selectedSections.length ? selectedSections : ["identity", "confirmed_skills", "portfolio_evidence"],
        expires_in_days: 14,
      });
      await loadShares();
    } catch (err) {
      setSharesErr(err instanceof Error ? err.message : "Could not create passport share.");
    }
  };

  const portfolioEvidence = Array.isArray(passport?.portfolio_evidence)
    ? (passport.portfolio_evidence as Array<{ artifact_id: string; title: string; contribution_role?: string; confirmed_skills?: string[] }>)
    : [];

  return (
    <div style={{ display: "grid", gap: "1rem", marginTop: "1rem" }}>
      <GlassEffect style={{ padding: "1.25rem" }}>
        <div className="panel-heading">
          <div>
            <span className="eyebrow">PASSPORT v2 INTEGRITY & CONFIRMED PORTFOLIO</span>
            <h2>Tamper-evident verification & share links</h2>
          </div>
          <button type="button" className="btn btn-primary" style={{ minHeight: 44 }} onClick={() => void handleVerifyIntegrity()}>
            <ShieldCheck size={14} /> Verify HMAC signature
          </button>
        </div>
        {verifyMsg && (
          <p style={{ color: "var(--teal)", marginBottom: "0.75rem" }} role="status">
            {verifyMsg}
          </p>
        )}
        {portfolioEvidence.length > 0 ? (
          <ul style={{ paddingLeft: "1.1rem", marginBottom: "0.85rem" }}>
            {portfolioEvidence.map((pe) => (
              <li key={pe.artifact_id}>
                <strong>{pe.title}</strong> ({pe.contribution_role || "Author"}) — {
                  Array.isArray(pe.confirmed_skills)
                    ? pe.confirmed_skills.map(extractSkillLabel).filter(Boolean).join(", ")
                    : "confirmed"
                }
              </li>
            ))}
          </ul>
        ) : (
          <p style={{ opacity: 0.78, marginBottom: "0.85rem" }}>No confirmed portfolio artifacts included in this Passport yet.</p>
        )}

        <div style={{ display: "flex", gap: "0.55rem", flexWrap: "wrap", alignItems: "center" }}>
          <input
            style={{ flex: "1 1 220px", minHeight: 44 }}
            value={shareLabel}
            onChange={(e) => setShareLabel(e.target.value)}
            placeholder="Share link label"
          />
          <button type="button" className="btn btn-ghost" style={{ minHeight: 44 }} onClick={() => void handleCreateShare()}>
            <Plus size={14} /> Issue revocable share link
          </button>
        </div>
        {sharesErr && <p className="inline-error">{sharesErr}</p>}

        {shares.length > 0 && (
          <div style={{ display: "grid", gap: "0.45rem", marginTop: "0.75rem" }}>
            {shares.map((sh) => (
              <div
                key={sh.id}
                style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem", padding: "0.55rem 0.75rem", borderRadius: "8px", border: "1px solid rgba(255,255,255,0.08)" }}
              >
                <span>
                  <strong>{sh.label}</strong> · {sh.status} · {sh.view_count} views
                </span>
                <div style={{ display: "flex", gap: "0.45rem" }}>
                  {sh.share_url_token && (
                    <button
                      type="button"
                      className="btn btn-ghost"
                      style={{ minHeight: 44 }}
                      onClick={() => void navigator.clipboard?.writeText(`/api/v1/passport/shared/${sh.share_url_token}`)}
                    >
                      <Copy size={13} /> Copy path
                    </button>
                  )}
                  {sh.status === "active" && (
                    <button
                      type="button"
                      className="btn btn-ghost"
                      style={{ minHeight: 44 }}
                      onClick={() => void revokePassportShare(sh.id).then(() => loadShares())}
                    >
                      Revoke
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </GlassEffect>
    </div>
  );
}

export function Phase6AdminPanels() {
  const [cohorts, setCohorts] = useState<Record<string, unknown> | null>(null);
  const [backlog, setBacklog] = useState<Record<string, unknown> | null>(null);
  const [usage, setUsage] = useState<Record<string, unknown> | null>(null);
  const [statusMsg, setStatusMsg] = useState("");

  const loadPhase6Admin = useCallback(async () => {
    if (apiMode === "mock") return;
    try {
      const [c, b, u] = await Promise.all([
        fetchAdminOutcomeLearning(),
        fetchAdminFeedbackBacklog(),
        fetchAdminUsageAnalytics(),
      ]);
      setCohorts(c);
      setBacklog(b);
      setUsage(u);
    } catch {
      /* non-admin or mock gracefully ignored */
    }
  }, []);

  useEffect(() => {
    void loadPhase6Admin();
  }, [loadPhase6Admin]);

  const items = Array.isArray(backlog?.items) ? (backlog.items as Array<Record<string, unknown>>) : [];
  const breakdown = Array.isArray(usage?.breakdown) ? (usage.breakdown as Array<Record<string, unknown>>) : [];

  return (
    <div style={{ display: "grid", gap: "1rem", marginTop: "1rem" }}>
      <div className="screen-metrics">
        <Metric
          label="COHORT LEARNING GATE"
          value={String(cohorts?.status ?? "loading").replaceAll("_", " ")}
          detail={`${String(cohorts?.current_unique_candidates ?? 0)} / ${String(cohorts?.minimum_required_candidates ?? 30)} distinct real candidates`}
          accent="purple"
        />
        <Metric
          label="FEEDBACK TRIAGE QUEUE"
          value={items.length}
          detail="Governance backlog (taxonomy untouched)"
          accent="amber"
        />
        <Metric
          label="USAGE EVENTS (NON-PII)"
          value={String(usage?.total_events ?? 0)}
          detail="Isolated from outcomes & scoring"
          accent="teal"
        />
      </div>

      {statusMsg && (
        <p style={{ color: "var(--teal)" }} role="status">
          {statusMsg}
        </p>
      )}

      <GlassEffect style={{ padding: "1.25rem" }}>
        <span className="eyebrow">TASK K · CONSENTED OUTCOME LEARNING</span>
        <h2>Cohort aggregation status</h2>
        <p style={{ opacity: 0.85, fontSize: "0.88rem" }}>
          {String(cohorts?.message ?? cohorts?.disclaimer ?? "Strict n >= 30 unique opted-in non-synthetic candidate threshold.")}
        </p>
      </GlassEffect>

      <GlassEffect style={{ padding: "1.25rem" }}>
        <span className="eyebrow">TASK M · FEEDBACK GOVERNANCE TRIAGE</span>
        <h2>Prioritized review backlog ({items.length})</h2>
        {items.length === 0 ? (
          <p style={{ opacity: 0.78 }}>No feedback items awaiting triage.</p>
        ) : (
          <div style={{ display: "grid", gap: "0.55rem", marginTop: "0.65rem" }}>
            {items.slice(0, 12).map((fb) => (
              <div
                key={String(fb.id)}
                style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem", padding: "0.65rem", borderRadius: "8px", border: "1px solid rgba(255,255,255,0.09)" }}
              >
                <span>
                  <strong>{String(fb.target_type)}</strong> ({String(fb.category)}) · status: {String(fb.review_status)} · severity:{" "}
                  {String(fb.severity ?? "medium")}
                </span>
                <button
                  type="button"
                  className="btn btn-ghost"
                  style={{ minHeight: 44 }}
                  onClick={() =>
                    void triageAdminFeedback(String(fb.id), {
                      review_status: "accepted_backlog",
                      severity: "medium",
                      priority_score: 75,
                    }).then(() => {
                      setStatusMsg("Feedback item triaged into governance backlog.");
                      void loadPhase6Admin();
                    })
                  }
                >
                  Mark accepted backlog
                </button>
              </div>
            ))}
          </div>
        )}
      </GlassEffect>

      <GlassEffect style={{ padding: "1.25rem" }}>
        <span className="eyebrow">TASK M · SEPARATED USAGE ANALYTICS</span>
        <h2>Feature interaction breakdown</h2>
        {breakdown.length === 0 ? (
          <p style={{ opacity: 0.78 }}>No product analytics events recorded yet.</p>
        ) : (
          <div style={{ display: "grid", gap: "0.4rem", marginTop: "0.5rem" }}>
            {breakdown.slice(0, 12).map((row, idx) => (
              <div key={idx} className="salary-row">
                <span>
                  {String(row.feature)} · {String(row.action)}
                </span>
                <strong>
                  {String(row.event_count)} events ({String(row.distinct_users)} users)
                </strong>
              </div>
            ))}
          </div>
        )}
      </GlassEffect>
    </div>
  );
}

