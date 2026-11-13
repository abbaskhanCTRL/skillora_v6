"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import Image from "next/image";
import { z } from "zod";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  Eye,
  EyeOff,
  GitBranch,
  KeyRound,
  LockKeyhole,
  Mail,
  ShieldCheck,
} from "lucide-react";
import { Robot } from "@/components/effects/robot";
import { GlassEffect } from "@/components/ui/glass-effect";
import {
  clearDemoSession,
  demoAccounts,
  demoRoleFromCredentials,
  setDemoSession,
} from "@/lib/auth";
import { apiMode, apiRequest, setAccessToken } from "@/lib/api";
import { useUiStore, type AppRole } from "@/lib/store";

type AuthMode = "signin" | "signup" | "forgot" | "reset" | "callback";
const emailRule = z.string().trim().email("Enter a valid email address.");
const passwordRule = z
  .string()
  .min(10, "Use at least 10 characters.")
  .max(120, "Password is too long.");

type AuthSession = {
  access_token?: string;
  token?: string;
  role?: string;
  user?: { role?: string };
  message?: string;
};

export function AuthPage({ mode }: { mode: AuthMode }) {
  const router = useRouter();
  const search = useSearchParams();
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const title =
    mode === "signin"
      ? "Your next move, clearly."
      : mode === "signup"
        ? "Start with a clearer signal."
        : mode === "forgot"
          ? "Get back to your account."
          : mode === "reset"
            ? "Choose a new password."
            : "Connecting your account…";
  const safeNext = useCallback(() => {
    const target = search.get("next");
    return target && target.startsWith("/") && !target.startsWith("//")
      ? target
      : "/dashboard";
  }, [search]);
  const acceptSession = useCallback(
    (result: AuthSession, fallbackRole: AppRole = "candidate") => {
      const dataPayload = (result as Record<string, unknown>)?.data as Record<string, unknown> | undefined;
      const token =
        result.access_token ??
        result.token ??
        (typeof dataPayload?.access_token === "string" ? dataPayload.access_token : undefined) ??
        (typeof dataPayload?.token === "string" ? dataPayload.token : undefined);
      if (token) setAccessToken(token);
      const returnedRole =
        result.role ??
        result.user?.role ??
        (typeof dataPayload?.role === "string" ? dataPayload.role : undefined) ??
        (typeof (dataPayload?.user as Record<string, unknown>)?.role === "string"
          ? (dataPayload?.user as Record<string, unknown>).role
          : undefined);
      const role: AppRole =
        returnedRole === "admin" ||
        returnedRole === "recruiter" ||
        returnedRole === "candidate"
          ? returnedRole
          : fallbackRole;
      if (apiMode === "mock") {
        setDemoSession(role === "admin" ? "admin" : "candidate");
      } else {
        clearDemoSession();
        useUiStore.getState().setRole(role);
      }
      router.replace(
        search.get("next") && safeNext() !== "/dashboard"
          ? safeNext()
          : role === "admin"
            ? "/admin"
            : safeNext(),
      );
    },
    [router, search, safeNext],
  );
  useEffect(() => {
    if (mode !== "callback") return;
    let cancelled = false;
    const finish = async () => {
      if (apiMode === "mock") {
        setDemoSession("candidate");
        router.replace("/dashboard");
        return;
      }
      const code = search.get("code");
      if (!code) {
        setErrors({
          form: "The identity provider did not return an authorization code. Please try again.",
        });
        return;
      }
      setSubmitting(true);
      try {
        const result = await apiRequest<AuthSession>("/auth/oauth/callback", {
          method: "POST",
          body: JSON.stringify({ code, state: search.get("state") }),
        });
        if (!cancelled) acceptSession(result);
      } catch (error) {
        if (!cancelled)
          setErrors({
            form:
              error instanceof Error
                ? error.message
                : "Authentication could not be completed.",
          });
      } finally {
        if (!cancelled) setSubmitting(false);
      }
    };
    void finish();
    return () => {
      cancelled = true;
    };
  }, [mode, router, search, acceptSession]);

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setErrors({});
    setNotice("");
    setSubmitting(true);
    const form = new FormData(event.currentTarget);
    const email = String(form.get("email") ?? "").trim();
    const value = String(form.get("password") ?? "");
    setPassword(value);
    if (mode === "forgot") {
      const parsed = emailRule.safeParse(email);
      if (!parsed.success) {
        setErrors({
          email: parsed.error.issues[0]?.message ?? "Check your email.",
        });
        setSubmitting(false);
        return;
      }
      try {
        if (apiMode === "live")
          await apiRequest("/auth/password-reset/request", {
            method: "POST",
            body: JSON.stringify({ email }),
          });
        setNotice(
          apiMode === "mock"
            ? "If this email matches a demo account, reset instructions are ready in this preview."
            : "If this email matches an account, reset instructions have been requested.",
        );
      } catch (error) {
        setErrors({
          form:
            error instanceof Error ? error.message : "Reset request failed.",
        });
      }
      setSubmitting(false);
      return;
    }
    if (mode === "reset") {
      const schema = z
        .object({
          token: z.string().trim().min(8, "Enter a valid reset token."),
          password: passwordRule,
          confirm: z.string(),
        })
        .refine((item) => item.password === item.confirm, {
          path: ["confirm"],
          message: "Passwords do not match.",
        });
      const parsed = schema.safeParse({
        token: String(form.get("token") ?? ""),
        password: value,
        confirm: String(form.get("confirmPassword") ?? ""),
      });
      if (!parsed.success) {
        setErrors(
          Object.fromEntries(
            parsed.error.issues.map((issue) => [
              issue.path[0]?.toString() ?? "password",
              issue.message,
            ]),
          ),
        );
        setSubmitting(false);
        return;
      }
      if (apiMode === "mock" && parsed.data.token !== "DEMO-RESET-2026") {
        setErrors({ token: "Use the sample token DEMO-RESET-2026." });
        setSubmitting(false);
        return;
      }
      try {
        if (apiMode === "live")
          await apiRequest("/auth/password-reset/confirm", {
            method: "POST",
            body: JSON.stringify({
              token: parsed.data.token,
              password: parsed.data.password,
            }),
          });
        setNotice(
          apiMode === "mock"
            ? "Demo password reset complete. Sign in with a sample account to continue."
            : "Password reset complete. Sign in with your new password.",
        );
      } catch (error) {
        setErrors({
          form:
            error instanceof Error ? error.message : "Password reset failed.",
        });
      }
      setSubmitting(false);
      return;
    }
    if (mode === "signup") {
      const schema = z
        .object({
          name: z.string().trim().min(2, "Add your name."),
          email: emailRule,
          password: passwordRule,
          confirm: z.string(),
        })
        .refine((item) => item.password === item.confirm, {
          path: ["confirm"],
          message: "Passwords do not match.",
        });
      const parsed = schema.safeParse({
        name: String(form.get("name") ?? ""),
        email,
        password: value,
        confirm: String(form.get("confirmPassword") ?? ""),
      });
      if (!parsed.success) {
        setErrors(
          Object.fromEntries(
            parsed.error.issues.map((issue) => [
              issue.path[0]?.toString() ?? "form",
              issue.message,
            ]),
          ),
        );
        setSubmitting(false);
        return;
      }
      if (apiMode === "mock") {
        setDemoSession("candidate");
        router.replace("/dashboard");
        return;
      }
      try {
        const result = await apiRequest<AuthSession>("/auth/register", {
          method: "POST",
          body: JSON.stringify({
            name: parsed.data.name,
            email: parsed.data.email,
            password: parsed.data.password,
          }),
        });
        if (result.access_token || result.token) {
          acceptSession(result);
          return;
        }
        setNotice(
          "Profile created. Your backend may require email verification before sign-in.",
        );
      } catch (error) {
        setErrors({
          form:
            error instanceof Error ? error.message : "Account creation failed.",
        });
      }
      setSubmitting(false);
      return;
    }
    const parsed = z
      .object({
        email: emailRule,
        password: z.string().min(8, "Enter your password."),
      })
      .safeParse({ email, password: value });
    if (!parsed.success) {
      setErrors(
        Object.fromEntries(
          parsed.error.issues.map((issue) => [
            issue.path[0]?.toString() ?? "form",
            issue.message,
          ]),
        ),
      );
      setSubmitting(false);
      return;
    }
    if (apiMode === "mock") {
      const role = demoRoleFromCredentials(email, value);
      if (!role) {
        setErrors({
          form: "That demo login did not match. Use one of the sample accounts below.",
        });
        setSubmitting(false);
        return;
      }
      setDemoSession(role);
      const nextPath = search.get("next");
      router.replace(
        nextPath && nextPath.startsWith("/") && !nextPath.startsWith("//")
          ? nextPath
          : role === "admin"
            ? "/admin"
            : "/dashboard",
      );
      return;
    }
    try {
      const result = await apiRequest<AuthSession>("/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: parsed.data.email,
          password: parsed.data.password,
        }),
      });
      acceptSession(result);
    } catch (error) {
      setErrors({
        form:
          error instanceof Error
            ? error.message
            : "Sign-in failed. Check your credentials.",
      });
      setSubmitting(false);
    }
  };

  const oauth = (provider: "google" | "github") => {
    if (apiMode === "live") {
      setErrors({
        form: `${provider === "google" ? "Google" : "GitHub"} OAuth SSO is not configured on this server. Sign in with your email and password.`,
      });
      return;
    }
    setDemoSession("candidate");
    router.replace("/dashboard");
  };

  if (mode === "callback")
    return (
      <main className="auth-page" id="main-content">
        <Robot variant="auth" />
        <GlassEffect className="auth-card callback-card">
          <span className="auth-mark">
            {submitting ? (
              <KeyRound size={21} />
            ) : errors.form ? (
              <LockKeyhole size={21} />
            ) : (
              <Check size={21} />
            )}
          </span>
          <span className="eyebrow">AUTH CALLBACK</span>
          <h1>
            {submitting
              ? "Checking your session."
              : errors.form
                ? "Connection paused."
                : "Session ready."}
          </h1>
          <p>
            {errors.form ??
              (apiMode === "mock"
                ? "The demo identity is active. Your product workspace is waiting."
                : "Your identity-provider response is being verified by the configured API.")}
          </p>
          {errors.form ? (
            <Link href="/signin" className="btn btn-ghost">
              Back to sign in <ArrowRight size={15} />
            </Link>
          ) : (
            <Link href="/dashboard" className="btn btn-primary">
              Continue <ArrowRight size={15} />
            </Link>
          )}
        </GlassEffect>
      </main>
    );

  const resetToken = search.get("token");
  const links =
    mode === "signin" ? (
      <>
        <Link href="/forgot-password">Forgot password?</Link>
        <span>
          NEW TO SKILLORA? <Link href="/signup">Create an account</Link>
        </span>
      </>
    ) : mode === "signup" ? (
      <span>
        ALREADY HAVE AN ACCOUNT? <Link href="/signin">Sign in</Link>
      </span>
    ) : mode === "forgot" || mode === "reset" ? (
      <Link href="/signin">
        <ArrowLeft size={13} /> Back to sign in
      </Link>
    ) : null;
  return (
    <main className="auth-page" id="main-content">
      <Robot variant="auth" />
      <div className="auth-side-copy">
        <Link href="/" className="auth-brand">
          <Image src="/brand/logo.svg" alt="" width={36} height={36} /> SKILLORA
        </Link>
        <div>
          <span className="eyebrow">
            <i /> CAREER INTELLIGENCE
          </span>
          <h2>
            Make your next step
            <br />
            more <em>intentional.</em>
          </h2>
          <p>
            Read the evidence. Understand the gap. Choose what to learn first.
          </p>
          <div className="auth-proof">
            <span>
              <ShieldCheck size={17} /> EXPLAINABLE SIGNALS
            </span>
            <span>
              <LockKeyhole size={17} /> PRIVACY-MINDED DEMO
            </span>
          </div>
        </div>
      </div>
      <GlassEffect className="auth-card">
        <Link className="back-home" href="/">
          <ArrowLeft size={14} /> HOME
        </Link>
        <span className="eyebrow">
          {mode === "signin"
            ? "WELCOME BACK"
            : mode === "signup"
              ? "CREATE YOUR PROFILE"
              : mode === "forgot"
                ? "ACCOUNT RECOVERY"
                : "RESET PASSWORD"}
        </span>
        <h1>{title}</h1>
        <p className="auth-intro">
          {mode === "signin"
            ? "Your readiness picture and next step are one sign-in away."
            : mode === "signup"
              ? "Try the interactive demo with a sample profile."
              : mode === "forgot"
                ? "Enter the address associated with your account."
                : "Set a new password for your account."}
        </p>
        {mode === "signin" && (
          <div className="oauth-row">
            <button type="button" onClick={() => oauth("google")}>
              <span className="google-g">G</span> Continue with Google
            </button>
            <button type="button" onClick={() => oauth("github")}>
              <GitBranch size={16} /> GitHub
            </button>
          </div>
        )}
        {mode === "signin" && (
          <div className="auth-divider">
            <span>OR WITH EMAIL</span>
          </div>
        )}
        <form className="auth-form" onSubmit={submit} noValidate>
          {mode === "signup" && (
            <label>
              Full name
              <div className="input-wrap">
                <span>◦</span>
                <input
                  autoComplete="name"
                  name="name"
                  placeholder="Alex Morgan"
                />
              </div>
              {errors.name && (
                <small className="field-error">{errors.name}</small>
              )}
            </label>
          )}
          {mode !== "reset" && (
            <label>
              Email address
              <div className="input-wrap">
                <Mail size={15} />
                <input
                  autoComplete="email"
                  name="email"
                  type="email"
                  placeholder="you@example.com"
                />
                {mode === "forgot" && (
                  <span className="input-tail">REQUIRED</span>
                )}
              </div>
              {errors.email && (
                <small className="field-error">{errors.email}</small>
              )}
            </label>
          )}
          {mode === "reset" && (
            <label>
              Reset token
              <div className="input-wrap">
                <KeyRound size={15} />
                <input
                  name="token"
                  type="text"
                  autoComplete="one-time-code"
                  defaultValue={resetToken ?? ""}
                  placeholder="DEMO-RESET-2026"
                />
              </div>
              {errors.token && (
                <small className="field-error">{errors.token}</small>
              )}
            </label>
          )}
          {(mode === "signin" || mode === "signup" || mode === "reset") && (
            <label>
              {mode === "reset" ? "New password" : "Password"}
              <div className="input-wrap">
                <KeyRound size={15} />
                <input
                  autoComplete={
                    mode === "signin" ? "current-password" : "new-password"
                  }
                  name="password"
                  type={showPassword ? "text" : "password"}
                  placeholder={
                    mode === "signup"
                      ? "At least 10 characters"
                      : "Enter your password"
                  }
                  onChange={(event) => setPassword(event.target.value)}
                />
                <button
                  className="input-toggle"
                  type="button"
                  onClick={() => setShowPassword(!showPassword)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
              {errors.password && (
                <small className="field-error">{errors.password}</small>
              )}
              {mode === "signup" && (
                <div
                  className="strength-meter"
                  aria-label={`Password strength ${Math.min(password.length * 8, 100)} percent`}
                >
                  <i
                    style={{ width: `${Math.min(password.length * 8, 100)}%` }}
                  />
                  <span>
                    {password.length >= 10
                      ? "GOOD STRENGTH"
                      : "10+ CHARACTERS RECOMMENDED"}
                  </span>
                </div>
              )}
            </label>
          )}
          {(mode === "signup" || mode === "reset") && (
            <label>
              Confirm password
              <div className="input-wrap">
                <KeyRound size={15} />
                <input
                  autoComplete="new-password"
                  name="confirmPassword"
                  type="password"
                  placeholder="Type it once more"
                />
              </div>
              {errors.confirm && (
                <small className="field-error">{errors.confirm}</small>
              )}
            </label>
          )}
          {mode === "reset" && !resetToken && (
            <small className="field-hint">Sample token: DEMO-RESET-2026</small>
          )}
          {errors.form && (
            <div className="form-error" role="alert">
              {errors.form}
            </div>
          )}
          {notice && (
            <div className="form-success" role="status">
              <Check size={15} />
              {notice}
            </div>
          )}
          <button
            className="btn btn-primary auth-submit"
            disabled={submitting}
            type="submit"
          >
            {submitting
              ? "CHECKING…"
              : mode === "signin"
                ? "Sign in"
                : mode === "signup"
                  ? "Create account"
                  : mode === "forgot"
                    ? "Send reset link"
                    : "Save password"}
            <ArrowRight size={15} />
          </button>
        </form>
        {mode === "signin" && apiMode === "mock" && (
          <div className="demo-hint">
            <span className="eyebrow">DEMO ACCOUNTS · SAMPLE DATA</span>
            <div>
              <small>CANDIDATE (SYNTHETIC MOCK)</small>
              <code>{demoAccounts.candidate.email}</code>
              <code>{demoAccounts.candidate.password}</code>
            </div>
            <p>
              Demo-only session. The sample workspace contains illustrative
              synthetic data.
            </p>
          </div>
        )}
        <div className="auth-footlinks">{links}</div>
        <p className="auth-terms">
          {apiMode === "mock"
            ? "By continuing, you agree to a synthetic demo session. No real account is created in mock mode."
            : "Authenticated sessions are verified server-side by the Skillora API."}
        </p>
      </GlassEffect>
    </main>
  );
}
