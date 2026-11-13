import { Suspense } from "react";
import { notFound } from "next/navigation";
import { AuthPage } from "@/components/auth/auth-page";
import { ClientRoutes } from "@/components/app/client-routes";

const authRoutes: Record<
  string,
  "signin" | "signup" | "forgot" | "reset" | "callback"
> = {
  signin: "signin",
  signup: "signup",
  "forgot-password": "forgot",
  "reset-password": "reset",
  "auth/callback": "callback",
};
const appRoutes = new Set([
  "dashboard",
  "resume",
  "profile",
  "jobs",
  "analyzer",
  "gaps",
  "workspace",
  "roles",
  "simulator",
  "assessment",
  "roadmap",
  "projects",
  "market",
  "reports",
  "passport",
  "copilot",
  "outcomes",
  "evidence",
  "strategy",
  "resources",
  "portfolio",
  "integrations",
  "settings",
  "recruiter",
  "institutional",
  "admin",
  "403",
  "500",
  "docs",
]);

export default async function RoutedPage({
  params,
}: {
  params: Promise<{ slug: string[] }>;
}) {
  const { slug } = await params;
  const route = slug.join("/");
  if (authRoutes[route])
    return (
      <Suspense
        fallback={<div className="route-loading">LOADING SECURE SESSION…</div>}
      >
        <AuthPage mode={authRoutes[route]!} />
      </Suspense>
    );
  if (
    appRoutes.has(slug[0] ?? "") &&
    (slug.length === 1 ||
      ((slug[0] === "jobs" || slug[0] === "roles") && slug.length === 2))
  )
    return <ClientRoutes route={`/${route}`} />;
  notFound();
}
