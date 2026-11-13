import Link from "next/link";
import {
  ArrowLeft,
  ArrowUpRight,
  Code2,
  Database,
  LockKeyhole,
  Network,
} from "lucide-react";
import { GlassEffect } from "@/components/ui/glass-effect";

export function DocsPage() {
  return (
    <main id="main-content" className="docs-page">
      <Link className="back-home" href="/">
        <ArrowLeft size={14} /> HOME
      </Link>
      <span className="eyebrow">
        <i /> DEMO GUIDE
      </span>
      <h1>API & product notes.</h1>
      <p className="docs-lede">
        A quick guide to what this preview demonstrates, which parts use sample
        data and how a FastAPI service can be connected.
      </p>
      <div className="docs-grid">
        <GlassEffect>
          <Code2 size={20} />
          <h2>Mock mode is on</h2>
          <p>
            With <code>NEXT_PUBLIC_USE_MOCKS=true</code>, the app serves
            deterministic sample profiles, role listings, score dimensions,
            skill gaps, forecasts, roadmap items and a scripted ten-agent trace.
          </p>
        </GlassEffect>
        <GlassEffect>
          <Network size={20} />
          <h2>Connect a backend</h2>
          <p>
            Set <code>NEXT_PUBLIC_USE_MOCKS=false</code>, configure{" "}
            <code>NEXT_PUBLIC_API_URL</code> and <code>NEXT_PUBLIC_WS_URL</code>
            , then generate OpenAPI types with <code>pnpm api:types</code>.
          </p>
        </GlassEffect>
        <GlassEffect>
          <Database size={20} />
          <h2>Illustrative data</h2>
          <p>
            Example jobs, salary bands, outcomes and market trends are for
            interaction demos only. They are not live labor-market data or a
            forecast of any person’s hiring outcome.
          </p>
        </GlassEffect>
        <GlassEffect>
          <LockKeyhole size={20} />
          <h2>Demo sessions</h2>
          <p>
            Candidate and admin sessions use a demo-only role cookie. No real
            account is created, and no access token is stored in browser
            localStorage.
          </p>
        </GlassEffect>
      </div>
      <Link className="btn btn-primary" href="/signin">
        Open the demo <ArrowUpRight size={15} />
      </Link>
    </main>
  );
}
