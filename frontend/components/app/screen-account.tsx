"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Check,
  Copy,
  FileText,
  KeyRound,
  Send,
  Sparkles,
  Trash2,
} from "lucide-react";
import { GlassEffect } from "@/components/ui/glass-effect";
import { Robot } from "@/components/effects/robot";
import {
  apiMode,
  apiRequest,
  setAccessToken,
  streamCopilotMessage,
  type CopilotStructuredResponse,
} from "@/lib/api";
import { clearDemoSession } from "@/lib/auth";
import { useSkilloraResource } from "@/lib/hooks";
import { useUiStore } from "@/lib/store";
import {
  AdminGovernanceScreen,
  LiveOutcomesScreen,
  SettingsGovernancePanels,
} from "@/components/app/screen-phase4-account";
import { Phase6CopilotPanels } from "@/components/app/screen-phase6-widgets";

function PageHeading({
  title,
  eyebrow,
  description,
  action,
}: {
  title: string;
  eyebrow: string;
  description?: string;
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
        {description && <p>{description}</p>}
      </div>
      {action && <div className="screen-header-action">{action}</div>}
    </div>
  );
}
const suggestions = [
  "Explain my current readiness and dimension weights",
  "What skill gaps have the highest priority?",
  "What prerequisite steps should I learn first?",
  "Summarize my assessment and project evidence",
];
type Message = {
  id: string;
  who: "user" | "copilot";
  text: string;
  citations?: string[];
  toolsInvoked?: string[];
  groundingMode?: string;
  turnId?: string;
  structuredResponse?: CopilotStructuredResponse;
};

type ChatHistorySession = {
  session_id: string;
  title?: string | null;
  created_at?: string | null;
  turns: Array<{
    id: string;
    role: string;
    content: string;
    citations?: Array<{ record_type?: string; record_id?: string; snippet?: string } | string>;
    tools_invoked?: string[];
    grounding_mode?: string;
    feedback?: string | null;
  }>;
};

function Copilot() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState(false);
  const [sessionId, setSessionId] = useState<string | undefined>(undefined);
  const [sessions, setSessions] = useState<ChatHistorySession[]>([]);
  const [showHistory, setShowHistory] = useState(false);
  const [feedback, setFeedback] = useState<Record<string, string>>({});
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (apiMode !== "live") return;
    apiRequest<{ sessions: ChatHistorySession[] }>("/chat/history")
      .then((res) => setSessions(res.sessions ?? []))
      .catch(() => {
        /* optional history load */
      });
  }, []);

  useEffect(
    () => end.current?.scrollIntoView({ behavior: "smooth", block: "end" }),
    [messages, pending],
  );

  const loadSession = (sess: ChatHistorySession) => {
    setSessionId(sess.session_id);
    setMessages(
      (sess.turns ?? []).map((t) => ({
        id: t.id,
        who: t.role === "assistant" ? "copilot" : "user",
        text: t.content,
        citations: (t.citations ?? []).map((c) =>
          typeof c === "string"
            ? c
            : [c.record_type, c.record_id, c.snippet].filter(Boolean).join(" · "),
        ),
        toolsInvoked: t.tools_invoked,
        groundingMode: t.grounding_mode,
        turnId: t.role === "assistant" ? t.id : undefined,
      })),
    );
    setShowHistory(false);
  };

  const ask = async (value: string) => {
    const text = value.trim();
    if (!text || pending) return;
    const id = `${Date.now()}`;
    const replyId = `${id}-reply`;
    setMessages((current) => [
      ...current,
      { id, who: "user", text },
      { id: replyId, who: "copilot", text: "", citations: [] },
    ]);
    setQuestion("");
    setPending(true);
    try {
      const result = await streamCopilotMessage(
        text,
        (partial) =>
          setMessages((current) =>
            current.map((message) =>
              message.id === replyId ? { ...message, text: partial } : message,
            ),
          ),
        { sessionId },
      );
      if (result.sessionId) setSessionId(result.sessionId);
      setMessages((current) =>
        current.map((message) =>
          message.id === replyId
            ? {
                ...message,
                text: result.answer,
                citations: result.citations,
                toolsInvoked: result.toolsInvoked,
                groundingMode: result.groundingMode,
                turnId: result.turnId,
                structuredResponse: result.structuredResponse,
              }
            : message,
        ),
      );
    } catch (error) {
      const message =
        error instanceof Error ? error.message : "Copilot request failed.";
      setMessages((current) =>
        current.map((item) =>
          item.id === replyId
            ? {
                ...item,
                text: `The copilot could not answer: ${message}`,
                citations: [],
              }
            : item,
        ),
      );
    } finally {
      setPending(false);
    }
  };

  const sendTurnFeedback = async (
    message: Message,
    kind: "helpful" | "not_helpful",
  ) => {
    setFeedback((current) => ({
      ...current,
      [message.id]: kind === "helpful" ? "Helpful" : "Review",
    }));
    if (apiMode === "live" && message.turnId) {
      try {
        await apiRequest("/chat/feedback", {
          method: "POST",
          body: JSON.stringify({ turn_id: message.turnId, feedback: kind }),
        });
      } catch {
        /* non-blocking telemetry */
      }
    }
  };

  return (
    <>
      <PageHeading
        title="Ask a question. Get a grounded answer."
        eyebrow="CAREER COPILOT"
        description={
          apiMode === "mock"
            ? "A sample answer streams from local fixtures and cites the demo profile. No language model is called in mock mode."
            : "Grounded against your persisted profile, 5-D analysis, roadmap, project and assessment tools with verified record citations."
        }
        action={
          apiMode === "live" ? (
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button
                type="button"
                className="btn btn-ghost"
                onClick={() => setShowHistory((v) => !v)}
              >
                {showHistory ? "Hide history" : `Sessions (${sessions.length})`}
              </button>
              {messages.length > 0 && (
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => {
                    setSessionId(undefined);
                    setMessages([]);
                  }}
                >
                  New session
                </button>
              )}
            </div>
          ) : undefined
        }
      />
      {showHistory && sessions.length > 0 && (
        <GlassEffect style={{ padding: "1rem", marginBottom: "1rem" }}>
          <span className="eyebrow">RECENT COPILOT SESSIONS</span>
          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", marginTop: "0.5rem" }}>
            {sessions.map((s) => (
              <button
                key={s.session_id}
                type="button"
                className={`chip ${sessionId === s.session_id ? "active" : ""}`}
                onClick={() => loadSession(s)}
              >
                {s.title || `Session ${s.session_id.slice(0, 8)}`}
              </button>
            ))}
          </div>
        </GlassEffect>
      )}
      <Phase6CopilotPanels />
      <div className="copilot-shell">
        <div className="copilot-transcript" aria-live="polite">
          {messages.length === 0 ? (
            <div className="copilot-empty">
              <Robot variant="empty" />
              <span className="eyebrow">
                <i />
                GROUNDED IN YOUR PROFILE
              </span>
              <h2>Your next question can be specific.</h2>
              <p>
                Start with readiness, evidence, role fit, or a focused learning
                step.
              </p>
              <div className="suggested-questions">
                {suggestions.map((suggestion) => (
                  <button
                    type="button"
                    key={suggestion}
                    onClick={() => void ask(suggestion)}
                  >
                    {suggestion}
                    <ArrowRight size={13} />
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((message) => (
              <article
                className={`chat-message ${message.who}`}
                key={message.id}
              >
                <div className="chat-avatar">
                  {message.who === "copilot" ? <Sparkles size={15} /> : "AM"}
                </div>
                <div className="chat-body">
                  <span className="eyebrow">
                    {message.who === "copilot"
                      ? `SKILLORA COPILOT · ${message.groundingMode ? message.groundingMode.toUpperCase() : apiMode === "mock" ? "SAMPLE" : "LIVE"}`
                      : "YOU"}
                  </span>
                  <p>
                    {message.text ||
                      (pending ? "…" : "No response was returned.")}
                  </p>
                  {message.structuredResponse && (
                    <div className="text-secondary" style={{ display: "grid", gap: "0.35rem", marginTop: "0.5rem" }}>
                      {(message.structuredResponse.stored_facts?.length ?? 0) > 0 && (
                        <div>
                          <strong>Stored facts:</strong>{" "}
                          {message.structuredResponse.stored_facts?.join(" · ")}
                        </div>
                      )}
                      {(message.structuredResponse.recommendations?.length ?? 0) > 0 && (
                        <div>
                          <strong>Recommendations:</strong>{" "}
                          {message.structuredResponse.recommendations?.join(" · ")}
                        </div>
                      )}
                      {(message.structuredResponse.hypothetical?.length ?? 0) > 0 && (
                        <div>
                          <strong>Hypothetical:</strong>{" "}
                          {message.structuredResponse.hypothetical?.join(" · ")}
                        </div>
                      )}
                      {(message.structuredResponse.unavailable?.length ?? 0) > 0 && (
                        <div style={{ opacity: 0.78 }}>
                          <strong>Unavailable / gaps in data:</strong>{" "}
                          {message.structuredResponse.unavailable?.join(" · ")}
                        </div>
                      )}
                    </div>
                  )}
                  {!!message.toolsInvoked?.length && (
                    <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap", marginTop: "0.4rem" }}>
                      {message.toolsInvoked.map((tool) => (
                        <span className="chip" key={tool}>
                          tool:{tool}
                        </span>
                      ))}
                    </div>
                  )}
                  {!!message.citations?.length && (
                    <div className="citation-chips">
                      {message.citations.map((citation) => (
                        <Link
                          key={citation}
                          href={
                            citation.toLowerCase().includes("gap")
                              ? "/gaps"
                              : citation.toLowerCase().includes("roadmap")
                                ? "/roadmap"
                                : citation.toLowerCase().includes("project")
                                  ? "/projects"
                                  : "/jobs"
                          }
                          title={`Open evidence: ${citation}`}
                        >
                          <FileText size={11} />
                          {citation}
                        </Link>
                      ))}
                    </div>
                  )}
                  {message.who === "copilot" && message.text && (
                    <div className="message-actions">
                      <button
                        type="button"
                        onClick={() => {
                          void navigator.clipboard?.writeText(message.text);
                          setFeedback((current) => ({
                            ...current,
                            [message.id]: "Copied",
                          }));
                        }}
                      >
                        <Copy size={12} />
                        {feedback[message.id] === "Copied" ? "COPIED" : "COPY"}
                      </button>
                      <button
                        type="button"
                        onClick={() => void sendTurnFeedback(message, "helpful")}
                      >
                        {feedback[message.id] === "Helpful"
                          ? "THANKS"
                          : "HELPFUL"}
                      </button>
                      <button
                        type="button"
                        onClick={() => void sendTurnFeedback(message, "not_helpful")}
                      >
                        {feedback[message.id] === "Review" ? "NOTED" : "FLAG"}
                      </button>
                    </div>
                  )}
                </div>
              </article>
            ))
          )}
          {pending && (
            <div className="chat-message copilot">
              <div className="chat-avatar">
                <Sparkles size={15} />
              </div>
              <div className="chat-body">
                <span className="eyebrow">
                  {apiMode === "mock"
                    ? "STREAMING SAMPLE EVIDENCE…"
                    : "STREAMING FROM COPILOT…"}
                </span>
                <div className="typing-dots">
                  <i />
                  <i />
                  <i />
                </div>
              </div>
            </div>
          )}
          <div ref={end} />
        </div>
        <form
          className="copilot-composer"
          onSubmit={(event) => {
            event.preventDefault();
            void ask(question);
          }}
        >
          <label className="sr-only" htmlFor="copilot-question">
            Ask the career copilot
          </label>
          <input
            id="copilot-question"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
            placeholder="Ask about a role, a gap or a next step…"
          />
          <button
            type="submit"
            className="send-button"
            aria-label="Send question"
            disabled={!question.trim() || pending}
          >
            <Send size={16} />
          </button>
          <span className="composer-note">
            {apiMode === "mock"
              ? "SCRIPTED SAMPLE STREAM · CHECK THE CITED EVIDENCE"
              : "FASTAPI STREAM · CHECK THE CITED EVIDENCE"}
          </span>
        </form>
      </div>
      <p className="screen-disclaimer">
        {apiMode === "mock"
          ? "Mock answers are illustrative examples, not professional or hiring advice."
          : "Live output is provided by the configured service; verify the source records for important decisions."}
      </p>
    </>
  );
}
type ApiKeyRecord = {
  id: string;
  name: string;
  secret?: string;
  last_used_at?: string | null;
};


function Settings() {
  const { data: apiKeys } = useSkilloraResource<ApiKeyRecord[]>(
    "api-keys",
    "/settings/api-keys",
    [],
  );
  const [preferences, setPreferences] = useState({
    target_weekly_hours: 8,
    learning_style: "hands_on",
    ai_copilot_enabled: true,
    proactive_copilot_enabled: true,
    allow_ollama_llm: false,
    email_digest: true,
    show_confidence_warnings: true,
  });
  const [savingPrefs, setSavingPrefs] = useState(false);
  const [keyValue, setKeyValue] = useState("");
  const [keyId, setKeyId] = useState("");
  const [keyName, setKeyName] = useState("Skillora personal key");
  const [showKey, setShowKey] = useState(false);
  const [message, setMessage] = useState("");
  const [signingOut, setSigningOut] = useState(false);

  useEffect(() => {
    if (apiMode !== "live") return;
    apiRequest<typeof preferences>("/settings/preferences")
      .then((res) => setPreferences((prev) => ({ ...prev, ...res })))
      .catch(() => {
        /* keep defaults if preferences not initialized */
      });
  }, []);

  const persistPreferences = async (next: typeof preferences) => {
    setPreferences(next);
    if (apiMode !== "live") {
      setMessage("Preference updated in mock mode.");
      return;
    }
    setSavingPrefs(true);
    try {
      const saved = await apiRequest<typeof preferences>("/settings/preferences", {
        method: "PATCH",
        body: JSON.stringify(next),
      });
      setPreferences((prev) => ({ ...prev, ...saved }));
      setMessage("Workspace preferences saved to PostgreSQL.");
    } catch (err) {
      setMessage(
        err instanceof Error ? err.message : "Could not save preferences.",
      );
    } finally {
      setSavingPrefs(false);
    }
  };
  const generate = async () => {
    try {
      if (apiMode === "live") {
        const created = await apiRequest<ApiKeyRecord>("/settings/api-keys", {
          method: "POST",
          body: JSON.stringify({ name: keyName }),
        });
        if (!created.secret)
          throw new Error(
            "The API did not return a one-time secret. No secret has been stored.",
          );
        setKeyId(created.id);
        setKeyValue(created.secret);
        setShowKey(true);
        setMessage(
          "Secret shown once in this view; copy it now. This page does not persist it.",
        );
      } else {
        const suffix = Array.from(
          crypto.getRandomValues(new Uint8Array(14)),
          (byte) => byte.toString(16).padStart(2, "0"),
        )
          .join("")
          .slice(0, 24);
        setKeyId(`demo-key-${Date.now()}`);
        setKeyValue(`sk-demo-${suffix}`);
        setShowKey(true);
        setMessage(
          "One-time demo value generated in memory. It is not a live API key.",
        );
      }
    } catch (error) {
      setMessage(
        error instanceof Error ? error.message : "Could not create an API key.",
      );
    }
  };
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(keyValue);
      setMessage("Copied to clipboard.");
    } catch {
      setMessage(
        "Clipboard access is unavailable. Select and copy the value manually.",
      );
    }
  };
  const revoke = async () => {
    try {
      if (apiMode === "live" && keyId)
        await apiRequest(`/settings/api-keys/${encodeURIComponent(keyId)}`, {
          method: "DELETE",
        });
      setKeyValue("");
      setKeyId("");
      setShowKey(false);
      setMessage(
        apiMode === "mock"
          ? "Demo key revoked in this view."
          : "API key revoked.",
      );
    } catch (error) {
      setMessage(
        error instanceof Error
          ? error.message
          : "Could not revoke the API key.",
      );
    }
  };
  const toggle = (
    name:
      | "ai_copilot_enabled"
      | "proactive_copilot_enabled"
      | "allow_ollama_llm"
      | "email_digest"
      | "show_confidence_warnings",
  ) => void persistPreferences({ ...preferences, [name]: !preferences[name] });
  const signOut = async () => {
    setSigningOut(true);
    try {
      if (apiMode === "live")
        await apiRequest("/auth/logout", { method: "POST" });
      clearDemoSession();
      setAccessToken(undefined);
      useUiStore.getState().setRole(null);
      window.location.assign("/");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Sign-out failed.");
      setSigningOut(false);
    }
  };
  return (
    <>
      <PageHeading
        title="Tune your workspace."
        eyebrow="SETTINGS"
        description="Preference toggles remain local to this view; account and key operations use the configured API in live mode."
      />
      <div className="settings-grid">
        <GlassEffect className="settings-card">
          <span className="eyebrow">PROFILE</span>
          <h2>{apiMode === "mock" ? "Sample candidate" : "Persistent profile"}</h2>
          <p>
            {apiMode === "mock"
              ? "Demo profile · candidate role · illustrative skills"
              : "Manage candidate identity, target role, resume selector, and user-confirmed skills in Profile & Skills."}
          </p>
          <div className="settings-fields">
            <label>
              Weekly learning target (hours)
              <input
                type="number"
                min={1}
                max={80}
                value={preferences.target_weekly_hours}
                onChange={(e) =>
                  setPreferences((prev) => ({
                    ...prev,
                    target_weekly_hours: Number(e.target.value) || 8,
                  }))
                }
              />
            </label>
            <label>
              Learning style
              <select
                value={preferences.learning_style}
                onChange={(e) =>
                  void persistPreferences({
                    ...preferences,
                    learning_style: e.target.value,
                  })
                }
              >
                <option value="hands_on">Hands-on projects</option>
                <option value="docs_first">Official documentation first</option>
                <option value="balanced">Balanced theory & practice</option>
              </select>
            </label>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
              <button
                type="button"
                className="btn btn-ghost"
                disabled={savingPrefs}
                onClick={() => void persistPreferences(preferences)}
              >
                {savingPrefs ? "Saving…" : "Save learning target"}{" "}
                <Check size={13} />
              </button>
              <Link href="/profile" className="btn btn-ghost">
                Edit full profile <ArrowRight size={13} />
              </Link>
            </div>
          </div>
        </GlassEffect>
        <GlassEffect className="settings-card">
          <span className="eyebrow">PREFERENCES · POSTGRESQL</span>
          <h2>Copilot & notification controls</h2>
          {(
            [
              ["ai_copilot_enabled", "Grounded AI Copilot enabled"],
              ["proactive_copilot_enabled", "Proactive event-driven Copilot insights"],
              ["allow_ollama_llm", "Allow optional local Ollama phrasing"],
              ["email_digest", "Email progress digest"],
              ["show_confidence_warnings", "Show extraction confidence warnings"],
            ] as const
          ).map(([key, label]) => (
            <label className="preference-row" key={key}>
              <span>
                {label}
                <small>
                  {apiMode === "live" ? "Persisted via /settings/preferences" : "Mock preview"}
                </small>
              </span>
              <input
                type="checkbox"
                checked={Boolean(preferences[key])}
                onChange={() => toggle(key)}
              />
            </label>
          ))}
        </GlassEffect>
        <GlassEffect className="settings-card key-management">
          <span className="eyebrow">DEVELOPER ACCESS</span>
          <h2>{apiMode === "mock" ? "Demo API keys" : "API keys"}</h2>
          <p>
            {apiMode === "mock"
              ? "Generate a fake, in-memory key to preview one-time reveal and revoke. It grants no access."
              : "A newly created secret is shown once. Store it securely outside the browser session."}
          </p>
          <label className="key-name-field">
            Key name
            <input
              value={keyName}
              onChange={(event) => setKeyName(event.target.value)}
              maxLength={64}
            />
          </label>
          {keyValue && showKey && (
            <div className="key-reveal">
              <code>{keyValue}</code>
              <button
                type="button"
                onClick={() => void copy()}
                title="Copy API key"
              >
                <Copy size={14} />
              </button>
            </div>
          )}
          {keyId && (
            <div className="key-meta">
              <span>Created just now</span>
              <span>Last used: never</span>
            </div>
          )}
          {apiMode === "live" &&
            apiKeys?.map((key) => (
              <div className="key-meta" key={key.id}>
                <span>{key.name}</span>
                <span>Last used: {key.last_used_at ?? "never"}</span>
              </div>
            ))}
          <div className="key-actions">
            <button
              className="btn btn-ghost"
              type="button"
              onClick={() => void generate()}
              disabled={!keyName.trim()}
            >
              <KeyRound size={14} /> Generate{" "}
              {apiMode === "mock" ? "demo " : ""}key
            </button>
            {keyValue && (
              <button
                className="text-link danger-link"
                type="button"
                onClick={() => void revoke()}
              >
                <Trash2 size={13} /> Revoke
              </button>
            )}
          </div>
          {message && (
            <p className="form-success key-message" role="status">
              <Check size={13} />
              {message}
            </p>
          )}
        </GlassEffect>
        <GlassEffect className="settings-card">
          <span className="eyebrow">CONNECTIONS</span>
          <h2>Service mode</h2>
          <div className="service-row">
            <i className="service-dot" />
            <span>
              {apiMode === "mock" ? "Mock fixtures" : "FastAPI mode"}
              <small>
                {apiMode === "mock"
                  ? "Active · local sample data"
                  : "API URL configured through environment"}
              </small>
            </span>
          </div>
          <div className="service-row">
            <i className={`service-dot ${apiMode === "mock" ? "off" : ""}`} />
            <span>
              Agent event stream
              <small>
                {apiMode === "mock"
                  ? "Scripted local trace"
                  : "WebSocket with polling fallback"}
              </small>
            </span>
          </div>
          <Link href="/docs" className="text-link">
            Backend connection notes <ArrowRight size={13} />
          </Link>
        </GlassEffect>
        <GlassEffect className="settings-card settings-danger">
          <span className="eyebrow">SESSION ACCESS</span>
          <h2>Sign out of browser</h2>
          <p>
            End your active browser session. Password changes, independent
            consents, data export, and permanent deletion are below.
          </p>
          <div className="danger-actions">
            <button
              className="btn btn-danger"
              type="button"
              onClick={() => void signOut()}
              disabled={signingOut}
            >
              {signingOut ? "Signing out…" : "Sign out this session"}
            </button>
          </div>
        </GlassEffect>
      </div>
      <SettingsGovernancePanels />
      <p className="screen-disclaimer">
        Tokens are held in memory and never written to localStorage. Settings
        shown here are illustrative unless the connected API confirms the
        operation.
      </p>
    </>
  );
}
export function AccountScreen({ route }: { route: string }) {
  const root = route.split("/").filter(Boolean)[0] ?? "copilot";
  if (root === "copilot") return <Copilot />;
  if (root === "outcomes") return <LiveOutcomesScreen />;
  if (root === "settings") return <Settings />;
  if (root === "admin") return <AdminGovernanceScreen />;
  return null;
}
