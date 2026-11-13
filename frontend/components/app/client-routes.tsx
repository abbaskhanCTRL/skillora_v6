"use client";

import { ArrowLeft, ArrowUpRight, RotateCcw } from "lucide-react";
import Link from "next/link";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { AppShell } from "@/components/app/app-shell";
import { CoreScreen } from "@/components/app/screen-core";
import { GrowthScreen } from "@/components/app/screen-growth";
import { AccountScreen } from "@/components/app/screen-account";
import { PassportScreen, ProjectsScreen } from "@/components/app/screen-phase3";
import { RecruiterScreen } from "@/components/app/screen-recruiter";
import {
  CareerStrategyScreen,
  EvidenceIntelligenceScreen,
} from "@/components/app/screen-phase6-intelligence";
import {
  IntegrationsPlatformScreen,
  LearningResourcesScreen,
  PortfolioIntelligenceScreen,
} from "@/components/app/screen-phase6-ecosystem";
import { InstitutionalScreen } from "@/components/app/screen-institutional";
import { DocsPage } from "@/components/app/docs-page";
import { Robot } from "@/components/effects/robot";

export function ClientRoutes({ route }: { route: string }) {
  const reducedMotion = useReducedMotion();
  if (route === "/docs") return <DocsPage />;
  if (route === "/403") return <ErrorScreen forbidden />;
  if (route === "/500") return <ErrorScreen />;
  const head = route.split("/")[1] ?? "";
  const screen = head === "projects" ? (
    <ProjectsScreen />
  ) : head === "passport" ? (
    <PassportScreen />
  ) : head === "recruiter" ? (
    <RecruiterScreen />
  ) : head === "institutional" ? (
    <InstitutionalScreen />
  ) : head === "evidence" ? (
    <EvidenceIntelligenceScreen />
  ) : head === "strategy" ? (
    <CareerStrategyScreen />
  ) : head === "resources" ? (
    <LearningResourcesScreen />
  ) : head === "portfolio" ? (
    <PortfolioIntelligenceScreen />
  ) : head === "integrations" ? (
    <IntegrationsPlatformScreen />
  ) : [
    "dashboard",
    "resume",
    "profile",
    "jobs",
    "analyzer",
    "gaps",
  ].includes(head) ? (
    <CoreScreen route={route} />
  ) : [
      "workspace",
      "roles",
      "simulator",
      "assessment",
      "roadmap",
      "market",
      "reports",
    ].includes(head) ? (
    <GrowthScreen route={route} />
  ) : (
    <AccountScreen route={route} />
  );
  return (
    <AppShell>
      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={route}
          className="route-transition"
          initial={
            reducedMotion ? false : { opacity: 0, y: 8, filter: "blur(3px)" }
          }
          animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
          exit={reducedMotion ? undefined : { opacity: 0, y: -4 }}
          transition={{
            duration: reducedMotion ? 0 : 0.22,
            ease: [0.22, 1, 0.36, 1],
          }}
        >
          {screen}
        </motion.div>
      </AnimatePresence>
    </AppShell>
  );
}

function ErrorScreen({ forbidden = false }: { forbidden?: boolean }) {
  return (
    <main id="main-content" className="error-page">
      <Robot variant="empty" />
      <span className="eyebrow">
        <i />
        {forbidden ? "ROLE ACCESS REQUIRED" : "DEMO SERVICE ERROR"}
      </span>
      <h1>
        {forbidden ? "403" : "500"}
        <span> / {forbidden ? "03" : "05"}</span>
      </h1>
      <p>
        {forbidden
          ? "This route belongs to the demo administrator. Switch to the admin account to continue."
          : "The demo service did not return a usable result. Retry this local view or return to your overview."}
      </p>
      <div>
        <Link
          className="btn btn-ghost"
          href={forbidden ? "/signin" : "/dashboard"}
        >
          <ArrowLeft size={14} />
          {forbidden ? "Switch account" : "Back to overview"}
        </Link>
        {!forbidden && (
          <Link className="btn btn-primary" href="/workspace">
            <RotateCcw size={14} /> Retry workspace <ArrowUpRight size={14} />
          </Link>
        )}
      </div>
    </main>
  );
}
