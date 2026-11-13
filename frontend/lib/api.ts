import type { components, paths } from "./api/schema";
import {
  copilotAnswer,
  agentDescriptions,
  agentNames,
  jobs,
  marketSeries,
  readiness,
  roadmap,
  sampleOutcomes,
  skills,
} from "./mock-data";
import { useUiStore, type AppRole } from "./store";

const baseUrl = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1"
).replace(/\/$/, "");
export const useMocks = process.env.NEXT_PUBLIC_USE_MOCKS === "true";
let accessToken: string | undefined;
let refreshInFlight: Promise<boolean> | null = null;
export type ApiPath = keyof paths & string;
export type DashboardApi = components["schemas"]["Dashboard"];
export type JobApi = components["schemas"]["Job"];

export class ApiError extends Error {
  status: number;
  retryAfter: number;
  constructor(message: string, status: number, retryAfter = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.retryAfter = retryAfter;
  }
}

export function setAccessToken(token?: string) {
  accessToken = token;
}
export function getAccessToken() {
  return accessToken;
}

type SessionPayload = {
  access_token?: unknown;
  token?: unknown;
  role?: unknown;
  user?: { role?: unknown };
};

function rememberSession(payload: unknown) {
  if (!payload || typeof payload !== "object") return;
  const session = payload as SessionPayload;
  const dataObj = (payload as Record<string, unknown>)?.data as Record<string, unknown> | undefined;
  const token =
    session.access_token ??
    session.token ??
    (typeof dataObj?.access_token === "string" ? dataObj.access_token : undefined) ??
    (typeof dataObj?.token === "string" ? dataObj.token : undefined);
  if (typeof token === "string") accessToken = token;
  const role =
    session.role ??
    session.user?.role ??
    (typeof dataObj?.role === "string" ? dataObj.role : undefined) ??
    (typeof (dataObj?.user as Record<string, unknown>)?.role === "string"
      ? (dataObj?.user as Record<string, unknown>).role
      : undefined);
  if (role === "candidate" || role === "recruiter" || role === "admin")
    useUiStore.getState().setRole(role as AppRole);
}

async function refreshBackendSession(): Promise<boolean> {
  if (useMocks) return false;
  if (refreshInFlight) return refreshInFlight;
  refreshInFlight = (async () => {
    try {
      const response = await fetch(`${baseUrl}/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: { "X-Request-ID": requestId() },
      });
      if (!response.ok) return false;
      let payload: unknown;
      try {
        payload = await response.json();
      } catch {
        payload = undefined;
      }
      rememberSession(payload);
      return true;
    } catch {
      return false;
    }
  })().finally(() => {
    refreshInFlight = null;
  });
  return refreshInFlight;
}

export function restoreBackendSession() {
  return refreshBackendSession();
}

function requestId() {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

function notifyError(detail: {
  status: number;
  retryAfter: number;
  message: string;
}) {
  if (typeof window !== "undefined")
    window.dispatchEvent(new CustomEvent("skillora:api-error", { detail }));
}

function mockBody(init: RequestInit): Record<string, unknown> {
  if (typeof init.body !== "string") return {};
  try {
    const parsed: unknown = JSON.parse(init.body);
    return parsed && typeof parsed === "object" && !Array.isArray(parsed)
      ? (parsed as Record<string, unknown>)
      : {};
  } catch {
    return {};
  }
}

async function mockRequest<T>(path: string, init: RequestInit): Promise<T> {
  await new Promise((resolve) => window.setTimeout(resolve, 180));
  const clean = path.split("?")[0] ?? path;
  const method = (init.method ?? "GET").toUpperCase();
  const body = mockBody(init);
  const fixtures: Record<string, unknown> = {
    "/dashboard": {
      overall_readiness: 74,
      overall: 74,
      dimensions: readiness,
      readiness,
      skills,
      jobs: jobs.slice(0, 3),
    },
    "/resumes": [
      {
        id: "resume-sample-01",
        filename: "alex-morgan-resume.pdf",
        status: "parsed",
        skill_count: 18,
      },
    ],
    "/jobs": jobs,
    "/gaps": skills.filter((skill) => skill.level < skill.required),
    "/market": {
      historical: marketSeries,
      forecast: marketSeries.filter((point) => point.forecast !== null),
      salary_bands: [],
      skill_cooccurrence: [],
      top_growing_skills: [],
    },
    "/roadmaps": roadmap,
    "/recommendations": jobs.slice(0, 6),
    "/outcomes": sampleOutcomes,
    "/outcomes/reminders/due": sampleOutcomes.filter(
      (outcome) => outcome.status === "Applied",
    ),
    "/reports": [
      {
        id: "sample-report-01",
        title: "Career readiness snapshot",
        status: "ready",
        created_at: "Sample · Today",
      },
    ],
    "/settings/api-keys": [],
    "/settings/preferences": {
      target_weekly_hours: 8,
      learning_style: "hands_on",
      ai_copilot_enabled: true,
      allow_ollama_llm: false,
      email_digest: true,
      show_confidence_warnings: true,
    },
    "/profile": {
      id: "profile-sample-01",
      user_id: "sample-user-01",
      display_name: "Alex Morgan",
      headline: "Data & Backend Systems Engineer",
      target_role: "Senior Data Platform Engineer",
      preferred_locations: ["Remote", "Bengaluru"],
      experience_years: 3.5,
      selected_resume_id: "resume-sample-01",
      bio: "Sample candidate profile for UI preview.",
      user_confirmed_skills: [
        { skill_name: "SQL", proficiency: 0.72, source: "user_confirmed" },
        { skill_name: "Python", proficiency: 0.84, source: "user_confirmed" },
      ],
      resume_extracted_skills: skills,
      completion_pct: 80,
      available_resumes: [
        { id: "resume-sample-01", filename: "alex-morgan-resume.pdf", status: "parsed", skill_count: 18 },
      ],
      updated_at: "Sample · Today",
    },
    "/profile/history": [
      { id: "hist-1", action: "profile.updated", created_at: "Sample · Today", summary: "Sample profile update" },
    ],
    "/analyses/list": [
      {
        id: "sample-analysis-01",
        job_id: jobs[0]?.id ?? "sample-001",
        job_title: jobs[0]?.title ?? "Data Platform Engineer",
        company: jobs[0]?.company ?? "Sample Corp",
        overall_readiness: 74,
        dimensions: readiness,
        created_at: "Sample · Today",
      },
    ],
    "/recommendations/transitions": {
      status: "ok",
      candidate_has_evidence: true,
      target_role: "Senior Data Platform Engineer",
      message: "Sample illustrative transitions (mock mode).",
      recommendations: [],
    },
    "/projects/recommendations": {
      analysis_id: "sample-analysis-01",
      has_gap_context: true,
      evidence_disclaimer:
        "Project submissions record portfolio evidence (project_evidence) only; they are NOT verified skill proficiency scores or external certifications.",
      projects: [],
    },
    "/passport": {
      schema_version: "skillora-passport-1.0",
      generated_at: "Sample · Today",
      raw_resume_excluded: true,
      included_sections: ["identity", "target_roles", "confirmed_skills"],
      available_sections: [
        "identity",
        "target_roles",
        "resume_evidence",
        "confirmed_skills",
        "assessment_evidence",
        "project_evidence",
        "roadmap_milestones",
        "analyses_summary",
      ],
      disclaimer: "Sample mock skill passport preview.",
      evidence_counts: {
        resume_extracted_skills: skills.length,
        user_confirmed_skills: 2,
        assessment_attempts: 0,
        projects_tracked: 0,
        completed_milestones: 2,
      },
      identity: {
        display_name: "Alex Morgan",
        headline: "Data & Backend Systems Engineer",
        experience_years: 3.5,
        experience_years_source: "user_confirmed",
        preferred_locations: ["Remote"],
      },
      target_roles: {
        target_role: "Senior Data Platform Engineer",
        career_interests: ["Data Engineering", "Distributed Systems"],
      },
      resume_evidence: [],
      confirmed_skills: [],
      assessment_evidence: [],
      project_evidence: [],
      roadmap_milestones: [],
      analyses_summary: [],
    },
    "/chat/history": [],
    "/resumes/tailored": [],
    "/chat": {
      answer: copilotAnswer,
      citations: ["gap:SQL", "job:sample-001"],
    },
    "/admin/health/ready": {
      status: "demo",
      detail: "No live service attached",
    },
    "/admin/agents/runs": [
      { id: "demo-run-741", status: "Completed", time: "Today · 10:40" },
      { id: "demo-run-728", status: "Completed", time: "Yesterday · 16:15" },
    ],
    "/admin/audit": [
      { event: "analysis.completed", actor: "demo-admin", time: "10:40:11" },
      { event: "profile.updated", actor: "demo-candidate", time: "09:22:05" },
    ],
    "/admin/users": [
      {
        id: "sample-user-01",
        name: "Alex Morgan",
        email: "demo@skillora.ai",
        role: "candidate",
        status: "Active",
      },
      {
        id: "sample-user-02",
        name: "Skillora admin",
        email: "admin@skillora.ai",
        role: "admin",
        status: "Active",
      },
    ],
    "/admin/tenants": [
      {
        id: "sample-tenant-01",
        name: "Personal workspace",
        users: 2,
        status: "Sample",
      },
    ],
    "/admin/metrics": {
      users_total: 2,
      active_users: 2,
      tenants_total: 1,
      resumes_total: 1,
      analyses_total: 1,
      outcomes_total: 4,
      notifications_unread: 1,
      active_shares: 1,
      is_synthetic: true,
    },
    "/admin/outcomes/analytics": {
      sample_size: 12,
      unique_opted_in_candidates: 4,
      minimum_cohort_size: 30,
      status: "insufficient_sample_size",
      readiness_outcome_correlation: null,
      proficiency_estimate_mae: null,
      hired_top_gaps: [],
      rejected_top_gaps: [],
    },
    "/notifications": {
      notifications: [
        {
          id: "sample-notif-1",
          category: "outcome_reminder",
          title: "Follow up on Platform Engineer application",
          body: "You applied 7 days ago. Update your status if you heard back.",
          action_url: "/outcomes",
          is_read: false,
          created_at: "Sample · Today",
        },
      ],
      unread_count: 1,
    },
    "/notifications/unread-count": { unread_count: 1 },
    "/settings/consents": {
      consents: {
        research_outcomes: false,
        recruiter_sharing: false,
        optional_ai_processing: false,
        product_analytics: false,
      },
      policy_note: "All optional consents default to disabled (opt-in).",
    },
    "/settings/export": {
      exported_at: "Sample · Today",
      raw_resume_excluded: true,
      user: { display_name: "Alex Morgan", role: "candidate" },
      consents: {
        research_outcomes: false,
        recruiter_sharing: false,
        optional_ai_processing: false,
        product_analytics: false,
      },
    },
    "/shares": {
      shares: [],
    },
    "/recruiter/candidates": {
      candidates: [],
      advisory_only: true,
    },
    "/recruiter/jobs": jobs.slice(0, 6),
  };
  if (clean === "/auth/logout" && method === "POST") return undefined as T;
  if (clean === "/auth/refresh" && method === "POST")
    return { role: "candidate" } as T;
  if (clean === "/auth/change-password" && method === "POST")
    return { status: "password_updated", ok: true } as T;
  if (clean === "/auth/me" && method === "DELETE")
    return { status: "deleted", deleted: true } as T;
  if (clean === "/notifications/read-all" && method === "POST")
    return { marked_read: 1 } as T;
  if (/^\/notifications\/[^/]+\/read$/.test(clean) && method === "PATCH")
    return { id: clean.split("/")[2], is_read: true } as T;
  if (clean === "/settings/consents" && method === "PATCH")
    return {
      consents: (body.consents as Record<string, boolean>) ?? {},
      updated: true,
    } as T;
  if (clean === "/shares" && method === "POST")
    return {
      id: `sample-share-${Date.now()}`,
      status: "active",
      scope: body.scope ?? {},
    } as T;
  if (/^\/shares\/[^/]+\/revoke$/.test(clean) && method === "POST")
    return { id: clean.split("/")[2], status: "revoked" } as T;
  if (clean === "/outcomes" && method === "POST")
    return {
      id: `sample-out-${Date.now()}`,
      target_role: body.target_role ?? "Platform Engineer",
      company: body.company ?? "Sample Corp",
      status: body.status ?? "applied",
      consent_research: Boolean(body.consent_research),
      milestones: [],
      is_archived: false,
    } as T;
  if (/^\/outcomes\/[^/]+$/.test(clean) && (method === "PATCH" || method === "DELETE"))
    return { id: clean.split("/")[2], updated: true, ...body } as T;
  if (/^\/outcomes\/[^/]+\/milestones$/.test(clean) && method === "POST")
    return { id: clean.split("/")[2], milestones: [body] } as T;
  if (clean === "/outcomes/consent" && method === "POST")
    return { consent_research: Boolean(body.consent_research) } as T;
  if (clean.startsWith("/auth/password-reset/"))
    return { ok: true, message: "Sample reset request recorded." } as T;
  if (clean === "/settings/api-keys" && method === "POST")
    return {
      id: `demo-key-${Date.now()}`,
      name: typeof body.name === "string" ? body.name : "Sample key",
      secret: `sk-demo-${requestId().replaceAll("-", "").slice(0, 24)}`,
      last_used_at: null,
    } as T;
  if (/^\/settings\/api-keys\/[^/]+$/.test(clean) && method === "DELETE")
    return undefined as T;
  if (clean === "/resumes" && method === "POST")
    return {
      id: "resume-sample-01",
      filename: "sample-resume.pdf",
      status: "queued",
      skill_count: 18,
    } as T;
  const proficiencyMatch = clean.match(
    /^\/resumes\/([^/]+)\/skills\/([^/]+)\/proficiency$/,
  );
  if (proficiencyMatch)
    return {
      resume_id: proficiencyMatch[1],
      skill_id: proficiencyMatch[2],
      proficiency: body.proficiency ?? 50,
      version: 1,
    } as T;
  if (/^\/resumes\/[^/]+\/proficiencies$/.test(clean))
    return {
      saved: true,
      updated: Array.isArray(body.skills) ? body.skills.length : 0,
    } as T;
  const resumeMatch = clean.match(/^\/resumes\/([^/]+)$/);
  if (resumeMatch)
    return {
      id: resumeMatch[1],
      filename: "alex-morgan-resume.pdf",
      status: "parsed",
      sections: ["Experience", "Projects", "Education"],
      skills,
    } as T;
  if (clean === "/jobs" && method === "GET") {
    const params = new URLSearchParams(path.split("?")[1] ?? "");
    const query = (params.get("q") ?? "").toLowerCase();
    const location = (params.get("location") ?? "").toLowerCase();
    return jobs.filter(
      (job) =>
        (!query ||
          `${job.title} ${job.company} ${job.skills.join(" ")}`
            .toLowerCase()
            .includes(query)) &&
        (!location || job.location.toLowerCase().includes(location)),
    ) as T;
  }
  if (clean === "/jobs/manual" && method === "POST")
    return {
      id: "sample-manual-role",
      title: "Analyzed role description",
      required_skills: ["Python", "SQL", "REST APIs"],
      optional_skills: ["Docker", "AWS"],
      compatibility: 74,
    } as T;
  if (clean === "/jobs/compare" && method === "POST")
    return jobs.slice(0, 4) as T;
  const jobMatch = clean.match(/^\/jobs\/([^/]+)$/);
  if (jobMatch) {
    const job = jobs.find((item) => item.id === jobMatch[1]);
    if (!job)
      throw new ApiError(`No sample job exists for ${jobMatch[1]}.`, 404);
    return job as T;
  }
  if (clean === "/analyses" && method === "POST")
    return { analysis_id: "sample-analysis-01", status: "completed" } as T;
  if (/^\/analyses\/[^/]+\/simulate$/.test(clean))
    return {
      current_readiness: 74,
      simulated_readiness: 83,
      delta: 9,
      highest_impact_skill: "SQL",
      illustrative: true,
    } as T;
  const assessmentMatch = clean.match(/^\/skills\/([^/]+)\/assessment$/);
  if (assessmentMatch)
    return {
      skill_id: assessmentMatch[1],
      score: 78,
      measured_level: 78,
      feedback: "Sample assessment result; review the answer explanations.",
    } as T;
  if (clean === "/agents/run")
    return { job_id: "demo-run-741", status: "queued" } as T;
  if (clean.startsWith("/agents/status/"))
    return {
      job_id: clean.split("/").at(-1),
      status: "completed",
      progress: 100,
      agents: agentNames.map((name, index) => ({
        name,
        description: agentDescriptions[index],
        status: "completed",
        progress: 100,
        duration_ms: 1200,
      })),
    } as T;
  if (fixtures[clean] !== undefined) return fixtures[clean] as T;
  throw new ApiError(`No mock fixture is defined for ${method} ${clean}.`, 501);
}

function extractMessage(payload: unknown, status: number) {
  if (payload && typeof payload === "object") {
    const record = payload as {
      detail?: unknown;
      message?: unknown;
      error?: unknown;
    };
    if (typeof record.message === "string") return record.message;
    if (typeof record.detail === "string") return record.detail;
    if (
      record.error &&
      typeof record.error === "object" &&
      "message" in record.error &&
      typeof record.error.message === "string"
    )
      return record.error.message;
    if (typeof record.error === "string") return record.error;
  }
  return status === 429
    ? "Too many requests. Please wait before trying again."
    : `Request failed (${status}).`;
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
  retried = false,
): Promise<T> {
  if (useMocks) return mockRequest<T>(path, init);
  const headers = new Headers(init.headers);
  headers.set("X-Request-ID", requestId());
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  const bodyIsFormData =
    typeof FormData !== "undefined" && init.body instanceof FormData;
  if (init.body && !bodyIsFormData && !headers.has("Content-Type"))
    headers.set("Content-Type", "application/json");
  let response: Response;
  try {
    response = await fetch(
      `${baseUrl}${path.startsWith("/") ? path : `/${path}`}`,
      { ...init, headers, credentials: "include" },
    );
  } catch (error) {
    const message =
      error instanceof Error && error.message
        ? `Network error while contacting backend API: ${error.message}`
        : "Network error while contacting backend API.";
    notifyError({ status: 0, retryAfter: 0, message });
    throw new ApiError(message, 0, 0);
  }
  if (
    response.status === 401 &&
    !retried &&
    !path.startsWith("/auth/refresh")
  ) {
    if (await refreshBackendSession()) return apiRequest<T>(path, init, true);
  }
  if (!response.ok) {
    let payload: unknown;
    try {
      payload = await response.json();
    } catch {
      payload = undefined;
    }
    const retryAfter = Math.max(
      0,
      Number(response.headers.get("Retry-After") ?? 0) || 0,
    );
    const message = extractMessage(payload, response.status);
    notifyError({ status: response.status, retryAfter, message });
    throw new ApiError(message, response.status, retryAfter);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

/** Path-constrained helper; pass the generated response type as R where the schema provides one. */
export function apiPathRequest<P extends ApiPath, R = unknown>(
  path: P,
  init: RequestInit = {},
) {
  return apiRequest<R>(path, init);
}

export async function apiDownload(
  path: string,
  retried = false,
): Promise<Blob> {
  if (useMocks)
    return new Blob(
      ["Sample report export is generated in the report screen."],
      { type: "text/plain" },
    );
  const headers = new Headers({ "X-Request-ID": requestId() });
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  let response: Response;
  try {
    response = await fetch(
      `${baseUrl}${path.startsWith("/") ? path : `/${path}`}`,
      { headers, credentials: "include" },
    );
  } catch (error) {
    const message =
      error instanceof Error && error.message
        ? `Network error while downloading file: ${error.message}`
        : "Network error while downloading file.";
    notifyError({ status: 0, retryAfter: 0, message });
    throw new ApiError(message, 0, 0);
  }
  if (response.status === 401 && !retried && (await refreshBackendSession()))
    return apiDownload(path, true);
  if (!response.ok) {
    let payload: unknown;
    try {
      payload = await response.json();
    } catch {
      payload = undefined;
    }
    const retryAfter = Math.max(
      0,
      Number(response.headers.get("Retry-After") ?? 0) || 0,
    );
    const message = extractMessage(payload, response.status);
    notifyError({ status: response.status, retryAfter, message });
    throw new ApiError(message, response.status, retryAfter);
  }
  return response.blob();
}

export type CopilotCitationItem =
  | string
  | {
      record_type?: string;
      record_id?: string;
      snippet?: string;
      label?: string;
      type?: string;
      id?: string;
      title?: string;
      source?: string;
    };

export type CopilotStructuredResponse = {
  stored_facts?: string[];
  recommendations?: string[];
  hypothetical?: string[];
  unavailable?: string[];
};

export type CopilotResult = {
  answer: string;
  citations: string[];
  rawCitations?: CopilotCitationItem[];
  toolsInvoked?: string[];
  groundingMode?: string;
  sessionId?: string;
  turnId?: string;
  structuredResponse?: CopilotStructuredResponse;
};

function citationLabels(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.map((item) => {
    if (typeof item === "string") return item;
    if (item && typeof item === "object") {
      const entry = item as Record<string, unknown>;
      const recordType = entry.record_type ?? entry.type;
      const recordId = entry.record_id ?? entry.id;
      const snippet = entry.snippet ?? entry.title ?? entry.source;
      const head = [recordType, recordId]
        .filter((part): part is string => typeof part === "string" && part.length > 0)
        .join(":");
      if (head && typeof snippet === "string" && snippet) {
        return `${head} · ${snippet}`;
      }
      return (
        [recordType, recordId, snippet]
          .filter((part): part is string => typeof part === "string" && part.length > 0)
          .join(":") || "Evidence citation"
      );
    }
    return "Evidence citation";
  });
}

export async function streamCopilotMessage(
  question: string,
  onChunk: (partial: string) => void,
  options?: { analysisId?: string; sessionId?: string },
): Promise<CopilotResult> {
  if (useMocks) {
    const answer = question.toLowerCase().includes("sql")
      ? copilotAnswer
      : `Based on the sample profile, ${jobs[0]!.title} is the closest listed role at ${jobs[0]!.match}% illustrative fit. Your strongest next step is to improve ${skills.find((skill) => skill.level < skill.required)?.name ?? "recent skill evidence"}. These are sample fixtures, not live job, market or hiring information.`;
    let partial = "";
    for (let index = 0; index < answer.length; index += 18) {
      await new Promise((resolve) => window.setTimeout(resolve, 24));
      partial += answer.slice(index, index + 18);
      onChunk(partial);
    }
    return {
      answer,
      citations: ["gap:SQL · SAMPLE PROFILE", "role:sample-001 · SAMPLE ROLE"],
      groundingMode: "mock",
    };
  }

  const send = async (retried = false): Promise<CopilotResult> => {
    const headers = new Headers({
      "Content-Type": "application/json",
      Accept: "text/event-stream, application/json",
      "X-Request-ID": requestId(),
    });
    if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
    const query = options?.sessionId
      ? `?session_id=${encodeURIComponent(options.sessionId)}`
      : "";
    let response: Response;
    try {
      response = await fetch(`${baseUrl}/chat${query}`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          message: question,
          ...(options?.analysisId ? { analysis_id: options.analysisId } : {}),
        }),
        credentials: "include",
      });
    } catch {
      const message =
        "The API is unreachable while streaming the copilot response.";
      notifyError({ status: 0, retryAfter: 0, message });
      throw new ApiError(message, 0);
    }
    if (response.status === 401 && !retried && (await refreshBackendSession()))
      return send(true);
    if (!response.ok) {
      let payload: unknown;
      try {
        payload = await response.json();
      } catch {
        payload = undefined;
      }
      const retryAfter = Math.max(
        0,
        Number(response.headers.get("Retry-After") ?? 0) || 0,
      );
      const message = extractMessage(payload, response.status);
      notifyError({ status: response.status, retryAfter, message });
      throw new ApiError(message, response.status, retryAfter);
    }
    const contentType =
      response.headers.get("Content-Type")?.toLowerCase() ?? "";
    if (contentType.includes("text/event-stream") && response.body) {
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let answer = "";
      let citations: string[] = [];
      let rawCitations: CopilotCitationItem[] = [];
      let toolsInvoked: string[] = [];
      let groundingMode: string | undefined;
      let sessionId: string | undefined;
      let turnId: string | undefined;
      let structuredResponse: CopilotStructuredResponse | undefined;
      const consume = (frame: string) => {
        const raw = frame
          .split("\n")
          .filter((line) => line.startsWith("data:"))
          .map((line) => line.slice(5).trim())
          .join("\n");
        if (!raw || raw === "[DONE]") return;
        try {
          const payload = JSON.parse(raw) as {
            reply?: string;
            answer?: string;
            content?: string;
            text?: string;
            token?: string;
            delta?: { content?: string };
            citations?: CopilotCitationItem[];
            tools_invoked?: string[];
            grounding_mode?: string;
            session_id?: string;
            turn_id?: string;
            structured_response?: CopilotStructuredResponse;
          };
          if (Array.isArray(payload.citations) && !citations.length) {
            rawCitations = payload.citations;
            citations = citationLabels(payload.citations);
          }
          if (Array.isArray(payload.tools_invoked) && !toolsInvoked.length) {
            toolsInvoked = payload.tools_invoked;
          }
          if (payload.grounding_mode) groundingMode = payload.grounding_mode;
          if (payload.session_id) sessionId = payload.session_id;
          if (payload.turn_id) turnId = payload.turn_id;
          if (payload.structured_response) {
            structuredResponse = payload.structured_response;
          }
          const fragment =
            payload.delta?.content ??
            payload.token ??
            payload.content ??
            payload.text ??
            payload.reply ??
            payload.answer ??
            "";
          if (fragment) {
            answer += fragment;
            onChunk(answer);
          }
        } catch {
          answer += raw;
          onChunk(answer);
        }
      };
      for (;;) {
        const { value, done } = await reader.read();
        buffer += decoder.decode(value, { stream: !done });
        const frames = buffer.split(/\r?\n\r?\n/);
        buffer = frames.pop() ?? "";
        frames.forEach(consume);
        if (done) break;
      }
      if (buffer.trim()) consume(buffer);
      return {
        answer,
        citations,
        rawCitations,
        toolsInvoked,
        groundingMode,
        sessionId,
        turnId,
        structuredResponse,
      };
    }
    const payload = (await response.json()) as {
      reply?: string;
      answer?: string;
      content?: string;
      citations?: CopilotCitationItem[];
      tools_invoked?: string[];
      grounding_mode?: string;
      session_id?: string;
      turn_id?: string;
      structured_response?: CopilotStructuredResponse;
    };
    const answer =
      payload.reply ??
      payload.answer ??
      payload.content ??
      "No answer was returned by the configured copilot service.";
    onChunk(answer);
    return {
      answer,
      citations: citationLabels(payload.citations),
      rawCitations: Array.isArray(payload.citations) ? payload.citations : [],
      toolsInvoked: Array.isArray(payload.tools_invoked)
        ? payload.tools_invoked
        : [],
      groundingMode: payload.grounding_mode,
      sessionId: payload.session_id,
      turnId: payload.turn_id,
      structuredResponse: payload.structured_response,
    };
  };
  return send();
}

export async function submitFeedback(payload: {
  target_type:
    | "extraction"
    | "recommendation"
    | "matching"
    | "copilot"
    | "roadmap"
    | "pathway"
    | "portfolio"
    | "resource"
    | "market"
    | "assessment";
  target_id?: string;
  rating: number;
  category?: string;
  comment?: string;
}) {
  return apiRequest<{
    id: string;
    review_status: string;
    created_at?: string | null;
  }>("/feedback", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function cancelAgentRun(runId: string) {
  return apiRequest<{ run_id: string; status: string; cancelled: boolean }>(
    `/agents/cancel/${encodeURIComponent(runId)}`,
    { method: "POST" },
  );
}

export const apiMode = useMocks ? "mock" : "live";
