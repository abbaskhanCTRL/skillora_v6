import { apiRequest } from "./api";

export type EvidenceGraphPayload = {
  nodes: Array<{ id: string; node_type: string; label: string; category?: string; metadata?: Record<string, unknown> }>;
  edges: Array<{ id: string; edge_type: string; source: string; target: string; confidence?: number }>;
  conflicts: Array<{
    conflict_key: string;
    conflict_type: string;
    severity: string;
    title: string;
    details: string;
    resolution_status: string;
    resolution_note?: string | null;
    resolved_at?: string | null;
  }>;
  freshness_summary: {
    stale_count: number;
    fresh_count: number;
    unknown_count: number;
    stale_skills: Array<{ skill_name: string; age_days: number; category: string }>;
  };
  summary: {
    total_nodes: number;
    total_edges: number;
    pending_conflicts: number;
    resolved_conflicts: number;
  };
};

export type LongitudinalAnalyticsPayload = {
  timeline: Array<{
    id: string;
    canonical_skill_id: string;
    skill_name: string;
    event_type: string;
    source_type: string;
    proficiency_value?: number | null;
    recorded_at?: string | null;
    details?: Record<string, unknown>;
  }>;
  progression_by_skill: Array<{
    skill_name: string;
    canonical_skill_id: string;
    first_seen_at?: string | null;
    last_updated_at?: string | null;
    current_proficiency?: number | null;
    delta?: number | null;
    events_count: number;
  }>;
  skills_needing_reassessment: Array<{
    skill_name: string;
    canonical_skill_id: string;
    days_since_update?: number | null;
    reason: string;
  }>;
  history_events_count: number;
};

export type CareerPathwaysPayload = {
  status: string;
  message?: string;
  pathways: Array<{
    pathway_id: string;
    title: string;
    target_role: string;
    explanation: string;
    transferable_skills: string[];
    required_additional_skills: string[];
    prerequisites: string[];
    comparison_metrics: {
      skill_overlap_pct: number;
      remaining_skill_gaps: number;
      estimated_guided_hours: number;
      advisory_compatibility?: number | null;
    };
    stages: Array<{ stage: number; role_title: string; focus: string }>;
  }>;
};

export type CareerPlanItem = {
  id: string;
  title: string;
  pathway_id: string;
  target_role: string;
  version: number;
  status: string;
  stages: Array<{ stage: number; title: string; focus_skills?: string[]; milestone_hint?: string }>;
  assumptions: string[];
  revision_history: Array<{ version: number; title: string; updated_at?: string }>;
  milestones: Array<{
    id: string;
    title: string;
    milestone_type: string;
    target_skill?: string | null;
    status: string;
    notes?: string | null;
    completed_at?: string | null;
  }>;
};

export type ScenarioOptimizerResult = {
  algorithm_version: string;
  strategy_mode: string;
  weekly_hours: number;
  horizon_weeks: number;
  baseline_readiness?: number | null;
  projected_readiness?: number | null;
  projected_gain: number;
  recommended_sequence: Array<{
    order?: number;
    skill_name: string;
    estimated_hours?: number;
    estimated_gain?: number;
    rationale?: string;
    prerequisites_satisfied?: boolean;
  }>;
  disclaimer: string;
  limitations?: string;
};

export type LearningResourceItem = {
  id: string;
  title: string;
  provider: string;
  url: string;
  skill_name: string;
  canonical_skill_id?: string | null;
  difficulty: string;
  resource_type: string;
  is_free: boolean;
  cost_note?: string | null;
  link_status: string;
  verified_at?: string | null;
  user_progress_status?: string | null;
  user_notes?: string | null;
};

export type PortfolioArtifactItem = {
  id: string;
  source_type: string;
  title: string;
  url?: string | null;
  contribution_role?: string | null;
  user_confirmed_contribution: boolean;
  shared_with_recruiters: boolean;
  inferred_skills: Array<{ skill_name: string; confidence?: number; source?: string }>;
  confirmed_skills: Array<{ skill_name?: string; canonical_skill_id?: string } | string>;
  documentation_excerpt?: string | null;
  synced_at?: string | null;
};

export type PassportShareItem = {
  id: string;
  label: string;
  included_sections: string[];
  status: string;
  expires_at?: string | null;
  share_url_token?: string;
  view_count: number;
  created_at?: string | null;
};

export type CopilotActionProposalItem = {
  id: string;
  action_type: string;
  title: string;
  rationale: string;
  payload: Record<string, unknown>;
  status: string;
  result_record_id?: string | null;
  created_at?: string | null;
  decided_at?: string | null;
};

export type AgentCollaborationPayload = {
  run_id: string;
  status: string;
  approval_status: string;
  collaboration_plan: {
    orchestration_mode?: string;
    total_agents?: number;
    stages?: string[];
    roles?: Record<string, string>;
  };
  verification_summary: {
    status?: string;
    checks?: Array<{ name: string; passed: boolean; detail?: string }>;
    human_interventions?: Array<{ action: string; note?: string | null; recorded_at: string }>;
  };
};

export type IntegrationCatalogItem = {
  provider: string;
  name: string;
  category: string;
  auth_mode: string;
  cost: string;
  status: string;
  description: string;
};

export type IntegrationTokenItem = {
  id: string;
  provider: string;
  label: string;
  masked_preview?: string;
  scopes: string[];
  is_revoked: boolean;
  created_at?: string | null;
};

export type WebhookEndpointItem = {
  id: string;
  url: string;
  events: string[];
  is_active: boolean;
  secret_version: number;
  signing_secret?: string;
  created_at?: string | null;
};

export const fetchEvidenceGraph = () => apiRequest<EvidenceGraphPayload>("/evidence/graph");
export const resolveEvidenceConflict = (payload: { conflict_key: string; conflict_type: string; status: string; resolution_note?: string }) =>
  apiRequest<{ conflict_key: string; resolution_status: string }>("/evidence/conflicts/resolve", {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchLongitudinalAnalytics = () => apiRequest<LongitudinalAnalyticsPayload>("/evidence/analytics");
export const fetchCareerPathways = () => apiRequest<CareerPathwaysPayload>("/strategy/pathways");
export const fetchCareerPlans = () => apiRequest<{ plans: CareerPlanItem[] }>("/strategy/plans");
export const saveCareerPlan = (payload: Record<string, unknown>) =>
  apiRequest<CareerPlanItem>("/strategy/plans", { method: "POST", body: JSON.stringify(payload) });
export const updateCareerMilestone = (id: string, payload: { status: string; notes?: string }) =>
  apiRequest<{ id: string; status: string }>(`/strategy/milestones/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const optimizeScenarioStrategy = (analysisId: string, payload: { strategy_mode: string; weekly_hours: number; horizon_weeks: number }) =>
  apiRequest<ScenarioOptimizerResult>(`/analyses/${encodeURIComponent(analysisId)}/strategy/optimize`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
export const compareSavedScenarios = (analysisId: string) =>
  apiRequest<{ analysis_id: string; baseline_readiness?: number | null; scenarios: Array<Record<string, unknown>> }>(
    `/analyses/${encodeURIComponent(analysisId)}/scenarios/compare`,
  );
export const softDeleteScenario = (id: string) => apiRequest<{ deleted: boolean }>(`/scenarios/${encodeURIComponent(id)}`, { method: "DELETE" });
export const restoreScenario = (id: string) => apiRequest<{ restored: boolean }>(`/scenarios/${encodeURIComponent(id)}/restore`, { method: "POST" });

export const fetchMarketObservatory = () => apiRequest<Record<string, unknown>>("/market/observatory");
export const fetchMarketCompare = (roleA: string, roleB: string) =>
  apiRequest<Record<string, unknown>>(`/market/compare?role_a=${encodeURIComponent(roleA)}&role_b=${encodeURIComponent(roleB)}`);
export const fetchMarketSubscriptions = () =>
  apiRequest<{ subscriptions: Array<Record<string, unknown>>; alerts: Array<Record<string, unknown>> }>("/market/subscriptions");
export const createMarketSubscription = (payload: { role_keyword?: string; skill_name?: string; min_demand?: number }) =>
  apiRequest<Record<string, unknown>>("/market/subscriptions", { method: "POST", body: JSON.stringify(payload) });
export const checkMarketSubscriptions = () => apiRequest<Record<string, unknown>>("/market/subscriptions/check", { method: "POST" });

export const fetchLearningResources = (skill?: string) =>
  apiRequest<{ resources: LearningResourceItem[]; disclaimer?: string }>(
    `/resources${skill ? `?skill=${encodeURIComponent(skill)}` : ""}`,
  );
export const addUserLearningResource = (payload: { title: string; url: string; skill_name: string; difficulty?: string; resource_type?: string }) =>
  apiRequest<LearningResourceItem>("/resources/user", { method: "POST", body: JSON.stringify(payload) });
export const verifyLearningResourceLink = (id: string) =>
  apiRequest<{ id: string; link_status: string; status_code?: number | null }>(`/resources/${encodeURIComponent(id)}/verify-link`);
export const updateLearningResourceProgress = (id: string, payload: { status: string; notes?: string }) =>
  apiRequest<{ resource_id: string; status: string }>(`/resources/${encodeURIComponent(id)}/progress`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const fetchPortfolioArtifacts = () => apiRequest<{ artifacts: PortfolioArtifactItem[] }>("/portfolio");
export const submitPortfolioArtifact = (payload: {
  source_type: string;
  title?: string;
  github_username?: string;
  repo?: string;
  url?: string;
  contribution_role?: string;
  summary_text?: string;
  documentation_text?: string;
  fetch_remote?: boolean;
}) => {
  const sourceType = payload.source_type === "project_summary" ? "project_doc" : payload.source_type;
  const title = (payload.title?.trim() || payload.repo?.trim() || "Project Artifact");
  const url = payload.url || (payload.repo && payload.repo.includes("/") ? `https://github.com/${payload.repo}` : undefined);
  const docText = payload.documentation_text || payload.summary_text;
  return apiRequest<{ artifact: PortfolioArtifactItem }>("/portfolio", {
    method: "POST",
    body: JSON.stringify({
      source_type: sourceType,
      title,
      url,
      documentation_text: docText,
      contribution_role: payload.contribution_role,
      fetch_github: payload.fetch_remote ?? true,
    }),
  });
};
export const confirmPortfolioArtifact = (id: string, payload: { confirmed_skills?: string[]; contribution_role?: string; shared_with_recruiters?: boolean }) =>
  apiRequest<PortfolioArtifactItem>(`/portfolio/${encodeURIComponent(id)}/confirm`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const verifyPassportIntegrity = (passport: Record<string, unknown>) =>
  apiRequest<{ valid: boolean; reason?: string; checked_at?: string }>("/passport/verify", {
    method: "POST",
    body: JSON.stringify(passport.integrity ? passport : { passport }),
  });
export const fetchPassportShares = () => apiRequest<{ shares: PassportShareItem[] }>("/passport/shares");
export const createPassportShare = (payload: { label: string; included_sections: string[]; expires_in_days?: number }) =>
  apiRequest<PassportShareItem>("/passport/shares", { method: "POST", body: JSON.stringify(payload) });
export const revokePassportShare = (id: string) =>
  apiRequest<{ id: string; status: string }>(`/passport/shares/${encodeURIComponent(id)}/revoke`, { method: "POST" });

export const fetchProactiveCopilot = () =>
  apiRequest<{ enabled: boolean; insights: Array<{ id: string; trigger_type: string; title: string; summary: string; recommended_route: string; priority: string }>; count?: number }>("/chat/proactive");
export const fetchCopilotActions = () => apiRequest<{ proposals: CopilotActionProposalItem[] }>("/chat/actions");
export const proposeCopilotAction = (payload: { action_type: string; title: string; rationale: string; payload: Record<string, unknown> }) =>
  apiRequest<CopilotActionProposalItem>("/chat/actions", { method: "POST", body: JSON.stringify(payload) });
export const approveCopilotAction = (id: string) =>
  apiRequest<CopilotActionProposalItem>(`/chat/actions/${encodeURIComponent(id)}/approve`, { method: "POST" });
export const rejectCopilotAction = (id: string) =>
  apiRequest<CopilotActionProposalItem>(`/chat/actions/${encodeURIComponent(id)}/reject`, { method: "POST" });

export const fetchAgentCollaboration = (runId: string) =>
  apiRequest<AgentCollaborationPayload>(`/agents/runs/${encodeURIComponent(runId)}/collaboration`);
export const interveneAgentRun = (runId: string, payload: { action: string; note?: string }) =>
  apiRequest<{ run_id: string; approval_status: string; verification_summary: AgentCollaborationPayload["verification_summary"] }>(
    `/agents/runs/${encodeURIComponent(runId)}/intervene`,
    { method: "POST", body: JSON.stringify(payload) },
  );

export const fetchOutcomeLearningCohorts = () => apiRequest<Record<string, unknown>>("/outcomes/learning/cohorts");
export const fetchAdminOutcomeLearning = () => apiRequest<Record<string, unknown>>("/admin/outcomes/learning");

export const fetchIntegrationCatalog = () => apiRequest<{ integrations: IntegrationCatalogItem[]; policy: string }>("/integrations/catalog");
export const fetchIntegrationTokens = () => apiRequest<{ tokens: IntegrationTokenItem[] }>("/integrations/tokens");
export const createIntegrationToken = (payload: { provider: string; label: string; token: string }) =>
  apiRequest<IntegrationTokenItem>("/integrations/tokens", { method: "POST", body: JSON.stringify(payload) });
export const revokeIntegrationToken = (id: string) =>
  apiRequest<{ id: string; is_revoked: boolean }>(`/integrations/tokens/${encodeURIComponent(id)}/revoke`, { method: "POST" });
export const importUserBundle = (payload: { skills?: Array<{ skill_name: string; proficiency?: number }>; portfolio?: Array<{ title: string; url?: string; summary?: string }> }) =>
  apiRequest<Record<string, unknown>>("/integrations/import", { method: "POST", body: JSON.stringify(payload) });
export const exportUserBundle = () => apiRequest<Record<string, unknown>>("/integrations/export");
export const fetchWebhooks = () =>
  apiRequest<{ endpoints: WebhookEndpointItem[]; deliveries: Array<Record<string, unknown>> }>("/integrations/webhooks");
export const createWebhook = (payload: { url: string; events: string[] }) =>
  apiRequest<WebhookEndpointItem>("/integrations/webhooks", { method: "POST", body: JSON.stringify(payload) });
export const rotateWebhookSecret = (id: string) =>
  apiRequest<{ id: string; secret_version: number; signing_secret: string }>(`/integrations/webhooks/${encodeURIComponent(id)}/rotate-secret`, {
    method: "POST",
  });
export const dispatchWebhookTest = (id: string, payload: { event_type: string; payload?: Record<string, unknown>; deliver_http?: boolean }) =>
  apiRequest<Record<string, unknown>>(`/integrations/webhooks/${encodeURIComponent(id)}/dispatch`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const fetchAdminFeedbackBacklog = () => apiRequest<Record<string, unknown>>("/admin/feedback/backlog");
export const triageAdminFeedback = (
  id: string,
  payload: { review_status: string; severity?: string; priority_score?: number; bug_reference?: string; resolution_note?: string },
) =>
  apiRequest<Record<string, unknown>>(`/feedback/${encodeURIComponent(id)}/review`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
export const recordProductAnalyticsEvent = (payload: { feature: string; action: string; metadata?: Record<string, unknown> }) =>
  apiRequest<Record<string, unknown>>("/analytics/events", { method: "POST", body: JSON.stringify(payload) });
export const fetchAdminUsageAnalytics = () => apiRequest<Record<string, unknown>>("/admin/analytics/usage");
