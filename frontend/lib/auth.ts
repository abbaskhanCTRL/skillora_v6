export type DemoRole = "candidate" | "admin";
import { useUiStore } from "./store";

const isExplicitMockMode = () => process.env.NEXT_PUBLIC_USE_MOCKS === "true";

export const demoAccounts = {
  candidate: { email: "demo@skillora.ai", password: "DemoSecurePassword2026!" },
} as const;

export function setDemoSession(role: DemoRole) {
  if (!isExplicitMockMode()) {
    clearDemoSession();
    return;
  }
  useUiStore.getState().setRole(role);
  const secure =
    window.location.protocol === "https:"
      ? "; Secure; SameSite=None"
      : "; SameSite=Lax";
  document.cookie = `skillora-demo=${role}; Path=/; Max-Age=28800${secure}`;
}

export function clearDemoSession() {
  useUiStore.getState().setRole(null);
  if (typeof document === "undefined") return;
  const secure =
    window.location.protocol === "https:"
      ? "; Secure; SameSite=None"
      : "; SameSite=Lax";
  document.cookie = `skillora-demo=; Path=/; Max-Age=0${secure}`;
}

export function demoRoleFromCredentials(
  email: string,
  password: string,
): DemoRole | null {
  if (!isExplicitMockMode()) return null;
  if (
    email.toLowerCase() === demoAccounts.candidate.email &&
    password === demoAccounts.candidate.password
  )
    return "candidate";
  return null;
}
