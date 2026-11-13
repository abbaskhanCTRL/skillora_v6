"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";
import Link from "next/link";
import Image from "next/image";
import {
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  GitBranch,
  LockKeyhole,
  Menu,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import {
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { TextMorph } from "@/components/effects/text-morph";
import { Robot } from "@/components/effects/robot";
import {
  Ring,
  RingChart,
  RingCenter,
  RingLegend,
} from "@/components/charts/ring-chart";
import { GlassEffect } from "@/components/ui/glass-effect";
import {
  agentDescriptions,
  agentNames,
  marketSeries,
  readiness,
  roadmap,
} from "@/lib/mock-data";

const navigation = [
  { href: "#top", label: "Home" },
  { href: "#platform", label: "Platform" },
  { href: "#agents", label: "Agents" },
  { href: "#insights", label: "Insights" },
];
const stats = [
  { value: 10, suffix: "", label: "Specialist agents", symbol: "⌘" },
  { value: 384, suffix: "D", label: "Semantic embeddings", symbol: "∿" },
  { value: 5, suffix: "D", label: "Explainable readiness", symbol: "◉" },
  { value: 4, suffix: "Q", label: "Demand forecast", symbol: "↗" },
];

function SiteHeader() {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const close = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    const resize = () => {
      if (window.innerWidth > 720) setOpen(false);
    };
    window.addEventListener("keydown", close);
    window.addEventListener("resize", resize);
    return () => {
      window.removeEventListener("keydown", close);
      window.removeEventListener("resize", resize);
    };
  }, []);
  return (
    <header className="marketing-header" id="top">
      <Link href="/" className="brand-mark" aria-label="Skillora home">
        <Image src="/brand/logo.svg" alt="" width={52} height={52} priority />
      </Link>
      <nav className="desktop-nav" aria-label="Main navigation">
        {navigation.map((item, index) => (
          <a
            className={index === 0 ? "active" : ""}
            href={item.href}
            key={item.label}
          >
            {item.label}
          </a>
        ))}
        <Link href="/signin" className="nav-signin">
          Sign in
        </Link>
      </nav>
      <Link href="/signup" className="header-start">
        Get started <ArrowUpRight size={14} />
      </Link>
      <button
        type="button"
        className={`mobile-menu-toggle ${open ? "is-open" : ""}`}
        aria-label={open ? "Close menu" : "Open menu"}
        aria-expanded={open}
        aria-controls="mobile-nav"
        onClick={() => setOpen(!open)}
      >
        {open ? <X size={20} /> : <Menu size={20} />}
      </button>
      <div
        className={`mobile-overlay ${open ? "visible" : ""}`}
        onClick={() => setOpen(false)}
        hidden={!open}
      >
        <nav
          id="mobile-nav"
          className="mobile-sheet"
          aria-label="Mobile navigation"
          onClick={(event) => event.stopPropagation()}
        >
          {navigation.map((item) => (
            <a key={item.label} href={item.href} onClick={() => setOpen(false)}>
              {item.label}
              <ArrowUpRight size={16} />
            </a>
          ))}
          <Link href="/signin" onClick={() => setOpen(false)}>
            Sign in
          </Link>
          <Link
            className="mobile-cta"
            href="/signup"
            onClick={() => setOpen(false)}
          >
            Get started <ArrowRight size={16} />
          </Link>
        </nav>
      </div>
    </header>
  );
}

function CountStat({
  item,
  index,
}: {
  item: (typeof stats)[number];
  index: number;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [count, setCount] = useState(0);
  useEffect(() => {
    const node = ref.current;
    if (!node) return;
    let started = false;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry?.isIntersecting || started) return;
        started = true;
        const reduce = window.matchMedia(
          "(prefers-reduced-motion: reduce)",
        ).matches;
        if (reduce) {
          setCount(item.value);
          return;
        }
        const start = performance.now() + 480 + index * 90;
        const frame = (now: number) => {
          if (now < start) {
            requestAnimationFrame(frame);
            return;
          }
          const progress = Math.min(1, (now - start) / (1500 + index * 80));
          setCount(Math.round(item.value * (1 - Math.pow(1 - progress, 3))));
          if (progress < 1) requestAnimationFrame(frame);
        };
        requestAnimationFrame(frame);
      },
      { threshold: 0.25 },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [item.value, index]);
  return (
    <div className="stat-item" ref={ref}>
      <span className="stat-symbol" aria-hidden="true">
        {item.symbol}
      </span>
      <div>
        <strong className="stat-value">
          {count}
          <small>{item.suffix}</small>
        </strong>
        <span className="stat-label">{item.label}</span>
      </div>
    </div>
  );
}

function SectionHeading({
  eyebrow,
  lead,
  words,
  className = "",
}: {
  eyebrow: string;
  lead: string;
  words: string[];
  className?: string;
}) {
  return (
    <div className={`section-heading ${className}`}>
      <span className="eyebrow">
        <i />
        {eyebrow}
      </span>
      <h2>
        <span className="sr-only">
          {lead} {words.join(" / ")}
        </span>
        <span aria-hidden="true">
          {lead} <TextMorph words={words} interval={3100} morphDuration={680} />
        </span>
      </h2>
    </div>
  );
}

function TrustRow() {
  return (
    <div className="trust-row">
      <div className="trust-rings" aria-hidden="true">
        <span>Py</span>
        <span>R</span>
        <span>◈</span>
      </div>
      <span className="trust-pill">Built on 100% open-source AI</span>
    </div>
  );
}

function Pipeline() {
  const [active, setActive] = useState(0);
  useEffect(() => {
    const nodes = Array.from(
      document.querySelectorAll<HTMLElement>("[data-agent-step]"),
    );
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting)
            setActive(Number((entry.target as HTMLElement).dataset.agentStep));
        });
      },
      { rootMargin: "-38% 0px -42% 0px" },
    );
    nodes.forEach((node) => observer.observe(node));
    return () => observer.disconnect();
  }, []);
  return (
    <div className="pipeline-layout">
      <div className="pipeline-sticky">
        <span className="eyebrow">
          <i />
          10 SPECIALISTS · ONE TRACE
        </span>
        <div className="pipeline-current">
          <span className="pipeline-pulse" />
          <small>ACTIVE SPECIALIST</small>
          <strong>{agentNames[active] ?? agentNames[0]}</strong>
          <p>
            {agentDescriptions[active] ??
              "Following the evidence through your analysis."}
          </p>
          <div className="pipeline-progress">
            <i
              style={{ width: `${((active + 1) / agentNames.length) * 100}%` }}
            />
          </div>
          <small>{String(active + 1).padStart(2, "0")} / 10 AGENTS</small>
        </div>
        <p className="pipeline-note">
          Each step leaves a trace. Open the workspace to watch a run unfold.
        </p>
        <Link href="/workspace" className="text-link">
          Open workspace <ArrowUpRight size={15} />
        </Link>
      </div>
      <div className="pipeline-list">
        {agentNames.map((name, index) => (
          <div
            data-agent-step={index}
            className={`pipeline-step ${index <= active ? "is-active" : ""}`}
            key={name}
          >
            <span className="pipeline-index">
              {String(index + 1).padStart(2, "0")}
            </span>
            <span className="pipeline-dot" />
            <div>
              <h3>{name}</h3>
              <p>{agentDescriptions[index]}</p>
            </div>
            <span className="pipeline-status">
              {index < active
                ? "COMPLETE"
                : index === active
                  ? "RUNNING"
                  : "QUEUED"}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function ReadinessDemo() {
  const [skill, setSkill] = useState(54);
  const [hovered, setHovered] = useState<number | null>(null);
  const score = Math.min(91, 74 + Math.round((skill - 54) * 0.18));
  const data = useMemo(
    () =>
      readiness.map((item, index) => ({
        ...item,
        value:
          index === 0
            ? Math.min(95, 62 + Math.round(skill * 0.3))
            : index === 1
              ? Math.min(90, 54 + Math.round(skill * 0.29))
              : item.value,
        maxValue: 100,
      })),
    [skill],
  );
  return (
    <div className="readiness-demo glass-effect">
      <div className="readiness-chart-wrap">
        <RingChart
          data={data}
          size={290}
          strokeWidth={11}
          ringGap={7}
          baseInnerRadius={50}
          hoveredIndex={hovered}
          onHoverChange={setHovered}
          defaultValue={score}
          defaultLabel="Overall readiness"
        >
          {data.map((item, index) => (
            <Ring key={item.label} index={index} animate />
          ))}
          <RingCenter defaultLabel="Overall readiness" />
        </RingChart>
        <span className="sample-tag">Sample data</span>
      </div>
      <div className="readiness-controls">
        <span className="eyebrow">
          <i />
          FIVE DIMENSIONS
        </span>
        <h3>Readiness, with the “why” attached.</h3>
        <p>
          Each dimension is a compatibility signal with a visible weight—not a
          hiring probability.
        </p>
        <RingLegend
          data={data}
          hoveredIndex={hovered}
          onHoverChange={setHovered}
        />
        <div className="slider-panel">
          <div className="slider-label">
            <label htmlFor="skill-level">Raise your SQL proficiency</label>
            <strong>
              {skill}
              <small>/100</small>
            </strong>
          </div>
          <input
            id="skill-level"
            type="range"
            min="0"
            max="100"
            value={skill}
            onChange={(event) => setSkill(Number(event.target.value))}
            style={{ "--slider-progress": `${skill}%` } as CSSProperties}
            aria-describedby="slider-ticks"
          />
          <div id="slider-ticks" className="slider-ticks">
            <span>0</span>
            <span>25</span>
            <span>50</span>
            <span>75</span>
            <span>100</span>
          </div>
          <div className="delta-readout">
            <span>ILLUSTRATIVE SIMULATION</span>
            <strong>
              Readiness {score}% <em>{score > 74 ? `+${score - 74}` : ""}</em>
            </strong>
          </div>
        </div>
      </div>
    </div>
  );
}

function GapPreview() {
  const rows = [
    { name: "SQL", level: 48, target: 82, state: "CRITICAL" },
    { name: "System design", level: 59, target: 75, state: "PARTIAL" },
    { name: "TypeScript", level: 66, target: 76, state: "PARTIAL" },
    { name: "Kubernetes", level: 32, target: 67, state: "MISSING" },
    { name: "React", level: 78, target: 75, state: "MATCHED" },
  ];
  return (
    <div className="gap-preview glass-effect">
      <div className="preview-head">
        <span>SKILL GAP MATRIX</span>
        <span className="muted-label">SAMPLE DATA · 18 SKILLS</span>
      </div>
      {rows.map((row) => (
        <div className="gap-row" key={row.name}>
          <span className="gap-skill">{row.name}</span>
          <div className="gap-bars">
            <i style={{ width: `${row.level}%` }} />
            <b style={{ left: `${row.target}%` }} />
          </div>
          <span className={`gap-state ${row.state.toLowerCase()}`}>
            {row.state}
          </span>
          <button
            className="why-mini"
            type="button"
            title={`${row.name}: evidence-aware sample comparison`}
          >
            ?
          </button>
        </div>
      ))}
      <div className="gap-footer">
        <span>
          <i className="legend-dot user" /> YOUR EVIDENCE
        </span>
        <span>
          <i className="legend-marker" /> ROLE REQUIREMENT
        </span>
        <Link href="/gaps">
          Explore gaps <ArrowUpRight size={14} />
        </Link>
      </div>
    </div>
  );
}

export function LandingPage() {
  return (
    <main id="main-content" className="landing-page">
      <SiteHeader />
      <section className="hero-section">
        <Robot variant="landing" />
        <div className="hero-content">
          <TrustRow />
          <h1 className="hero-title">
            <span>Intelligence</span>
            <span>
              Designed To{" "}
              <TextMorph
                words={["Evolve", "Adapt", "Explain", "Compete"]}
                interval={2600}
                morphDuration={680}
              />
            </span>
          </h1>
          <p className="hero-subhead">
            Skillora reads your resume, decodes live job demand and shows
            exactly what to learn next — explainable, measurable, open-source.
          </p>
          <div className="hero-actions">
            <Link href="/signup" className="btn btn-primary">
              Get started <ArrowUpRight size={16} />
            </Link>
            <a href="#agents" className="btn btn-ghost">
              Watch the agents <ArrowDownRight size={16} />
            </a>
          </div>
          <p className="hero-footnote">
            <Sparkles size={13} /> CLEAR SIGNALS. PRACTICAL NEXT STEPS.
          </p>
        </div>
        <div className="hero-bottomline">
          <span>CAREER INTELLIGENCE, WITH RECEIPTS.</span>
          <a href="#platform" aria-label="Explore the platform">
            SCROLL TO EXPLORE <ArrowDownRight size={14} />
          </a>
        </div>
      </section>
      <section className="stats-bar" aria-label="Platform specifications">
        {stats.map((item, index) => (
          <CountStat item={item} index={index} key={item.label} />
        ))}
      </section>

      <section id="platform" className="content-section problem-section">
        <div className="section-topline">
          <span>01 / THE DIFFERENCE</span>
          <span>BEYOND KEYWORD MATCHING</span>
        </div>
        <SectionHeading
          eyebrow="A BETTER READ ON FIT"
          lead="From static match to"
          words={["Evidence", "Context", "Clarity"]}
        />
        <div className="compare-grid">
          <GlassEffect className="compare-card muted-card">
            <div className="compare-icon">
              <span>01</span>
              <span className="compare-line" />
            </div>
            <span className="eyebrow">TYPICAL ATS SIGNAL</span>
            <h3>A keyword score. Little context.</h3>
            <p>
              A term appears in the resume. The score rises. Whether the work
              shows real proficiency can remain unclear.
            </p>
            <ul>
              <li>Keyword presence</li>
              <li>One-dimensional rank</li>
              <li>Limited explanation</li>
            </ul>
          </GlassEffect>
          <GlassEffect className="compare-card active-card">
            <div className="compare-icon">
              <span>02</span>
              <span className="compare-line active" />
            </div>
            <span className="eyebrow">SKILLORA SIGNAL</span>
            <h3>A readiness picture you can inspect.</h3>
            <p>
              Multiple specialists compare skills, evidence and role
              context—then show where your next effort matters.
            </p>
            <ul>
              <li>Evidence-linked skills</li>
              <li>Five clear dimensions</li>
              <li>Reasons and next steps</li>
            </ul>
            <span className="card-corner">EXPLAINABLE BY DESIGN</span>
          </GlassEffect>
        </div>
      </section>

      <section id="agents" className="content-section agents-section">
        <div className="section-topline">
          <span>02 / THE PIPELINE</span>
          <span>TRACEABLE · ROLE-FOCUSED · REVIEWABLE</span>
        </div>
        <SectionHeading
          eyebrow="MULTI-AGENT WORKSPACE"
          lead="Ten specialists. One"
          words={["Thread", "Trace", "Answer"]}
        />
        <p className="section-lede">
          A sequence you can follow—not a black box that asks you to trust a
          number.
        </p>
        <Pipeline />
      </section>

      <section id="readiness" className="content-section readiness-section">
        <div className="section-topline">
          <span>03 / ROLE READINESS</span>
          <span>ILLUSTRATIVE DATASET</span>
        </div>
        <SectionHeading
          eyebrow="FIVE-DIMENSION MODEL"
          lead="Read the signal. Then"
          words={["Adjust", "Explore", "Explain"]}
        />
        <p className="section-lede">
          See how a single proficiency change could shift an illustrative
          compatibility indicator.
        </p>
        <ReadinessDemo />
      </section>

      <section id="insights" className="content-section gaps-section">
        <div className="section-topline">
          <span>04 / YOUR NEXT MOVE</span>
          <span>EVIDENCE OVER GUESSWORK</span>
        </div>
        <div className="split-showcase">
          <div>
            <SectionHeading
              eyebrow="SKILL GAP MATRIX"
              lead="Find the gap behind"
              words={["The Score", "The Signal", "The Story"]}
              className="align-left"
            />
            <p className="section-lede left-lede">
              Compare demonstrated skill levels with a role’s requirements.
              Expand a row in the app to inspect evidence and reason codes.
            </p>
            <Link href="/gaps" className="btn btn-ghost">
              View gap matrix <ArrowRight size={15} />
            </Link>
            <div className="impact-note">
              <span>HIGHEST-IMPACT EXAMPLE</span>
              <strong>SQL · +8 readiness points</strong>
              <small>Illustrative scenario, not a promise.</small>
            </div>
          </div>
          <GapPreview />
        </div>
      </section>

      <section className="content-section market-section">
        <div className="section-topline">
          <span>05 / DEMAND CONTEXT</span>
          <span>HISTORY + SCENARIO FORECAST</span>
        </div>
        <div className="market-grid">
          <div>
            <SectionHeading
              eyebrow="MARKET INTELLIGENCE"
              lead="Put skills in"
              words={["Context", "Demand", "Motion"]}
              className="align-left"
            />
            <p className="section-lede left-lede">
              Historical skill demand and an illustrative four-quarter forecast
              help frame—not guarantee—where requirements may move.
            </p>
            <div className="market-metrics">
              <div>
                <strong>+18%</strong>
                <span>Sample AI-role demand</span>
              </div>
              <div>
                <strong>4 Q</strong>
                <span>Forward scenario</span>
              </div>
            </div>
            <span className="sample-tag inline">
              Sample data · illustrative only
            </span>
          </div>
          <GlassEffect className="chart-card">
            <div className="chart-heading">
              <div>
                <span className="eyebrow">SKILL DEMAND INDEX</span>
                <strong>Python · sample trend</strong>
              </div>
              <span className="chart-legend">
                <i /> HISTORY <i className="forecast-dot" /> FORECAST
              </span>
            </div>
            <div className="market-chart">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={marketSeries}
                  margin={{ top: 12, right: 10, left: -20, bottom: 0 }}
                >
                  <XAxis
                    dataKey="quarter"
                    tick={{ fill: "#898b9b", fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                    interval={2}
                  />
                  <YAxis
                    domain={[35, 90]}
                    tick={{ fill: "#898b9b", fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={{
                      background: "#111114",
                      border: "1px solid rgba(255,255,255,.12)",
                      borderRadius: 8,
                      fontFamily: "inherit",
                    }}
                  />
                  <Line
                    type="monotone"
                    dataKey="demand"
                    stroke="#2E5BFF"
                    strokeWidth={2.4}
                    dot={false}
                    connectNulls={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="forecast"
                    stroke="#00DFC1"
                    strokeWidth={2.4}
                    strokeDasharray="5 5"
                    dot={false}
                    connectNulls
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <div className="chart-caption">
              <span>
                <i className="legend-dot blue" /> HISTORICAL SIGNAL
              </span>
              <span>
                <i className="legend-dot teal" /> FORECAST BAND SHOWN IN APP
              </span>
            </div>
          </GlassEffect>
        </div>
      </section>

      <section className="content-section explain-section">
        <div className="section-topline">
          <span>06 / SHOW YOUR WORK</span>
          <span>REASONS · EVIDENCE · PROVENANCE</span>
        </div>
        <SectionHeading
          eyebrow="EXPLAINABILITY"
          lead="Every signal has a"
          words={["Reason", "Source", "Context"]}
        />
        <GlassEffect className="evidence-card">
          <div className="evidence-rail">
            <span>WHY IS SQL CRITICAL?</span>
            <span className="evidence-status">
              <i /> EXPLAINED
            </span>
          </div>
          <div className="evidence-main">
            <div className="evidence-score">
              <span>SKILL GAP</span>
              <strong>34</strong>
              <small>POINTS</small>
            </div>
            <div className="evidence-copy">
              <h3>It appears often, but evidence is thin.</h3>
              <p>
                In this sample comparison, SQL appears in 7 of 12 target roles.
                Your profile shows basic exposure but no recent project
                evidence.
              </p>
              <div className="evidence-chips">
                <span>
                  <i />7 / 12 ROLES
                </span>
                <span>RESUME · SKILLS SECTION</span>
                <span>REASON · HIGH DEMAND + GAP</span>
              </div>
            </div>
          </div>
          <div className="evidence-foot">
            <span>Compatibility indicator—not a hiring probability.</span>
            <Link href="/copilot">
              Ask the copilot <ArrowUpRight size={14} />
            </Link>
          </div>
        </GlassEffect>
      </section>

      <section className="content-section roadmap-section">
        <div className="section-topline">
          <span>07 / A PRACTICAL PATH</span>
          <span>PERSONALIZED · ITERATIVE</span>
        </div>
        <div className="roadmap-head">
          <SectionHeading
            eyebrow="LEARNING ROADMAP"
            lead="Progress in"
            words={["Phases", "Steps", "Loops"]}
            className="align-left"
          />
          <p className="section-lede left-lede">
            Start with foundations, move into your role’s core stack, then build
            toward advanced work. Adjust it as your evidence changes.
          </p>
        </div>
        <div className="roadmap-track">
          {roadmap.map((phase, index) => (
            <div className="roadmap-phase" key={phase.phase}>
              <div
                className="roadmap-marker"
                style={{ "--phase-color": phase.color } as CSSProperties}
              >
                {phase.phase}
              </div>
              <div className="roadmap-card glass-effect">
                <div className="roadmap-phase-top">
                  <span>PHASE {phase.phase}</span>
                  <span>{phase.duration}</span>
                </div>
                <h3>{phase.title}</h3>
                <ul>
                  {phase.items.map((item) => (
                    <li key={item}>
                      <span className="check-circle" />
                      {item}
                    </li>
                  ))}
                </ul>
                <span className="roadmap-arrow">
                  {index < roadmap.length - 1
                    ? "NEXT PHASE →"
                    : "KEEP ITERATING ↗"}
                </span>
              </div>
            </div>
          ))}
        </div>
        <Link href="/roadmap" className="text-link">
          Explore your roadmap <ArrowRight size={15} />
        </Link>
      </section>

      <section className="content-section security-section">
        <div className="section-topline">
          <span>08 / BUILT FOR TRUST</span>
          <span>OPEN-SOURCE FOUNDATIONS</span>
        </div>
        <div className="security-grid">
          <div>
            <SectionHeading
              eyebrow="SECURITY & OPEN-SOURCE"
              lead="Transparent by"
              words={["Default", "Design", "Principle"]}
              className="align-left"
            />
            <p className="section-lede left-lede">
              The demo uses illustrative sample data. Production controls depend
              on deployment configuration and are not represented as a
              certification claim.
            </p>
          </div>
          <GlassEffect className="security-panel">
            <div>
              <ShieldCheck size={21} />
              <span>
                <strong>Role-aware routes</strong>
                <small>Candidate and admin demo roles</small>
              </span>
            </div>
            <div>
              <LockKeyhole size={21} />
              <span>
                <strong>Privacy-minded session</strong>
                <small>Demo session cookie; no browser token storage</small>
              </span>
            </div>
            <div>
              <GitBranch size={21} />
              <span>
                <strong>Built on open-source tools</strong>
                <small>Inspectable APIs, explicit mock/live boundary</small>
              </span>
            </div>
          </GlassEffect>
        </div>
      </section>

      <section className="final-cta">
        <Robot variant="landing" className="cta-robot" />
        <div className="cta-orbit" />
        <span className="eyebrow">
          <i />
          MAKE YOUR NEXT MOVE CLEAR
        </span>
        <h2>
          Ready to see
          <br />
          what fits{" "}
          <TextMorph words={["Next", "Now", "Best"]} interval={3000} />
        </h2>
        <p>
          Start with a resume. Leave with a clearer picture of your options and
          the work that matters next.
        </p>
        <div className="hero-actions">
          <Link href="/signup" className="btn btn-primary">
            Explore your readiness <ArrowUpRight size={16} />
          </Link>
          <Link href="/signin" className="btn btn-ghost">
            Sign in <ArrowRight size={15} />
          </Link>
        </div>
      </section>
      <footer className="site-footer">
        <Link href="/" className="footer-brand">
          <Image src="/brand/logo.svg" alt="" width={28} height={28} /> SKILLORA
        </Link>
        <span>CAREER INTELLIGENCE, WITH RECEIPTS.</span>
        <div>
          <Link href="/docs">API docs</Link>
          <a
            href={process.env.NEXT_PUBLIC_REPO_URL || "https://github.com/"}
            target="_blank"
            rel="noreferrer"
          >
            GitHub <ArrowUpRight size={12} />
          </a>
          <span>
            © {new Date().getFullYear()} SKILLORA · SAMPLE DATA IS ILLUSTRATIVE
          </span>
        </div>
      </footer>
    </main>
  );
}
