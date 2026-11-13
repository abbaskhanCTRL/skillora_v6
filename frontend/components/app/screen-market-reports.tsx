"use client";

import { Fragment, useEffect, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Check,
  Download,
  FileText,
  Sparkles,
} from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Ring,
  RingCenter,
  RingChart,
  RingLegend,
} from "@/components/charts/ring-chart";
import { jsPDF } from "jspdf";
import { GlassEffect } from "@/components/ui/glass-effect";
import {
  jobs,
  marketSeries,
  overallReadiness,
  skills,
} from "@/lib/mock-data";
import type { Job } from "@/lib/mock-data";
import { Metric, PageHeading } from "@/components/app/screen-shared";
import { Phase6MarketObservatoryWidget } from "@/components/app/screen-phase6-widgets";
import { apiDownload, apiMode, apiRequest } from "@/lib/api";
import { useSkilloraResource } from "@/lib/hooks";

type MarketPoint = {
  quarter: string;
  demand: number | null;
  forecast: number | null;
};
type MarketSnapshot = {
  series?: MarketPoint[];
  growing_skills?: Array<{ name: string; growth?: number }>;
  skill_cooccurrence?: Array<{
    skill?: string;
    skill_a?: string;
    skill_b?: string;
    with_skill?: string;
    count: number;
  }>;
  demand_share?: Array<{
    label: string;
    value: number;
    maxValue?: number;
    weight?: number;
    color?: string;
  }>;
  salary_bands?: Array<{ title: string; band: string }>;
};
type MarketPayload = MarketPoint[] | MarketSnapshot;

export function MarketScreen() {
  const {
    data: marketData,
    isLoading,
    error,
  } = useSkilloraResource<MarketPayload>("market", "/market", marketSeries);
  const { data: jobData } = useSkilloraResource<Job[]>("jobs", "/jobs", jobs);
  if (apiMode === "live" && !marketData)
    return (
      <>
        <PageHeading
          title="See skills in market context."
          eyebrow="MARKET INTELLIGENCE"
          description="Historical and forecast signals from the configured API."
        />
        <GlassEffect
          className="live-resource-state"
          role={error ? "alert" : "status"}
        >
          <span className="eyebrow">
            {error ? "MARKET FEED UNAVAILABLE" : "LOADING MARKET SIGNALS"}
          </span>
          <p>
            {error instanceof Error
              ? error.message
              : isLoading
                ? "Fetching market history and forecast…"
                : "The API did not return a market series."}
          </p>
        </GlassEffect>
      </>
    );
  const series = Array.isArray(marketData)
    ? marketData
    : (marketData?.series ?? []);
  const expanded = series.map((point, index) => ({
    ...point,
    lower: point.forecast === null ? null : point.forecast - (3 + (index % 2)),
    upper: point.forecast === null ? null : point.forecast + (4 + (index % 2)),
  }));
  const sampleCooccur: NonNullable<MarketSnapshot["skill_cooccurrence"]> = [
    { skill_a: "Python", skill_b: "SQL", count: 44 },
    { skill_a: "Python", skill_b: "Cloud", count: 38 },
    { skill_a: "Python", skill_b: "TypeScript", count: 33 },
    { skill_a: "SQL", skill_b: "Cloud", count: 31 },
    { skill_a: "SQL", skill_b: "Testing", count: 28 },
    { skill_a: "TypeScript", skill_b: "Testing", count: 26 },
  ];
  const sampleShare = [
    { label: "Python", value: 31, maxValue: 100, weight: 31, color: "#2E5BFF" },
    { label: "SQL", value: 24, maxValue: 100, weight: 24, color: "#00DFC1" },
    { label: "Cloud", value: 19, maxValue: 100, weight: 19, color: "#D0BCFF" },
    {
      label: "TypeScript",
      value: 16,
      maxValue: 100,
      weight: 16,
      color: "#F5B544",
    },
    {
      label: "Testing",
      value: 10,
      maxValue: 100,
      weight: 10,
      color: "#49FCDD",
    },
  ];
  const snapshot = Array.isArray(marketData) ? undefined : marketData;
  const cooccur =
    snapshot?.skill_cooccurrence ?? (apiMode === "mock" ? sampleCooccur : []);
  const cooccurSkills = [
    ...new Set(
      cooccur
        .flatMap((pair) => [
          pair.skill_a,
          pair.skill_b,
          pair.skill,
          pair.with_skill,
        ])
        .filter((value): value is string => Boolean(value)),
    ),
  ].slice(0, 6);
  const demandShare = (
    snapshot?.demand_share ?? (apiMode === "mock" ? sampleShare : [])
  ).map((item, index) => ({
    ...item,
    maxValue: item.maxValue ?? 100,
    weight: item.weight ?? item.value,
    color:
      item.color ??
      ["#2E5BFF", "#00DFC1", "#D0BCFF", "#F5B544", "#49FCDD"][index % 5],
  }));
  const growing =
    snapshot?.growing_skills ??
    (apiMode === "mock"
      ? [
          { name: "SQL", growth: 18 },
          { name: "Cloud", growth: 15 },
          { name: "Testing", growth: 12 },
        ]
      : []);
  const salaries =
    snapshot?.salary_bands ??
    (apiMode === "mock"
      ? (jobData ?? [])
          .slice(0, 5)
          .map((job) => ({ title: job.title, band: job.salary }))
      : []);
  const forecastQuarters = series.filter(
    (point) => point.forecast !== null,
  ).length;
  return (
    <>
      <PageHeading
        title="See skills in market context."
        eyebrow={`MARKET INTELLIGENCE · ${apiMode === "mock" ? "SAMPLE SERIES" : "API SERIES"}`}
        description={
          apiMode === "mock"
            ? "A fabricated history and scenario forecast illustrates how demand may be framed; it is not live labor-market data."
            : "Historical and forecast signals returned by the configured API. Verify source coverage before relying on them."
        }
      />
      <div className="screen-metrics">
        <Metric
          label={
            apiMode === "mock" ? "SAMPLE ROLE DEMAND" : "MARKET SERIES POINTS"
          }
          value={apiMode === "mock" ? "+18%" : series.length}
          detail={
            apiMode === "mock"
              ? "Illustrative year-over-year index"
              : "Returned by the API"
          }
          accent="teal"
        />
        <Metric
          label="FORECAST HORIZON"
          value={forecastQuarters || "—"}
          suffix={forecastQuarters ? " Q" : ""}
          detail={
            forecastQuarters
              ? "Forecast quarters returned"
              : "No forecast supplied"
          }
          accent="blue"
        />
        <Metric
          label="SKILLS TRACKED"
          value={skills.length}
          detail="Taxonomy context"
          accent="purple"
        />
        <Metric
          label="SOURCE STATUS"
          value={apiMode === "mock" ? "SAMPLE" : "CONNECTED"}
          detail={
            apiMode === "mock"
              ? "No live external source"
              : "Configured service response"
          }
          accent="amber"
        />
      </div>
      <GlassEffect className="market-full-chart">
        <div className="panel-heading">
          <div>
            <span className="eyebrow">
              SKILL DEMAND INDEX ·{" "}
              {apiMode === "mock" ? "PYTHON SAMPLE" : "API RESPONSE"}
            </span>
            <h2>Historical sample + forecast band</h2>
          </div>
          <span className="illustrative-tag">
            {apiMode === "mock"
              ? "Illustrative only"
              : "API data · verify source"}
          </span>
        </div>
        <div className="large-chart">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
              data={expanded}
              margin={{ top: 12, right: 12, left: -15, bottom: 0 }}
            >
              <defs>
                <linearGradient id="marketBand" x1="0" x2="0" y1="0" y2="1">
                  <stop offset="0%" stopColor="#00DFC1" stopOpacity={0.18} />
                  <stop offset="100%" stopColor="#00DFC1" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="rgba(255,255,255,.065)" vertical={false} />
              <XAxis
                dataKey="quarter"
                tick={{ fill: "#91929e", fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                domain={[35, 95]}
                tick={{ fill: "#91929e", fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                contentStyle={{
                  background: "#111114",
                  border: "1px solid rgba(255,255,255,.12)",
                  borderRadius: 8,
                }}
              />
              <ReferenceLine
                x="Q4 ’25"
                stroke="#6e7080"
                strokeDasharray="4 4"
              />
              <Area
                dataKey="upper"
                stackId="forecast"
                stroke="none"
                fill="transparent"
                connectNulls={false}
              />
              <Area
                dataKey="lower"
                stackId="forecast"
                stroke="none"
                fill="url(#marketBand)"
                connectNulls={false}
              />
              <Line
                dataKey="demand"
                name="Historical"
                stroke="#2E5BFF"
                strokeWidth={2.5}
                dot={false}
                connectNulls={false}
              />
              <Line
                dataKey="forecast"
                name="Forecast"
                stroke="#00DFC1"
                strokeWidth={2.2}
                strokeDasharray="5 5"
                dot={false}
                connectNulls
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <p className="panel-caption">
          {apiMode === "mock"
            ? "Demo history/forecast values are not measurements or guarantees."
            : "Chart values are API-reported; underlying source dates and forecast methodology depend on your service."}
        </p>
      </GlassEffect>
      <div className="market-lower">
        <GlassEffect className="market-breakdown">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">
                SKILL CO-OCCURRENCE {apiMode === "mock" ? "· SAMPLE" : "· API"}
              </span>
              <h2>Common skill pairings</h2>
            </div>
          </div>
          {cooccur.length ? (
            <div className="cooccur-heatmap-wrap">
              <div
                className="cooccur-heatmap"
                role="table"
                aria-label="Skill pair co-occurrence heatmap"
                style={{
                  gridTemplateColumns: `86px repeat(${cooccurSkills.length}, minmax(42px, 1fr))`,
                }}
              >
                <span className="heatmap-corner" role="columnheader">
                  SKILL
                </span>
                {cooccurSkills.map((skill) => (
                  <span
                    className="heatmap-header"
                    role="columnheader"
                    key={skill}
                  >
                    {skill}
                  </span>
                ))}
                {cooccurSkills.map((row) => (
                  <Fragment key={row}>
                    <span className="heatmap-row-label" role="rowheader">
                      {row}
                    </span>
                    {cooccurSkills.map((column) => {
                      const item = cooccur.find(
                        (pair) =>
                          (pair.skill_a === row && pair.skill_b === column) ||
                          (pair.skill_a === column && pair.skill_b === row) ||
                          (pair.skill === row && pair.with_skill === column) ||
                          (pair.skill === column && pair.with_skill === row),
                      );
                      const value = row === column ? 100 : (item?.count ?? 0);
                      return (
                        <span
                          className="heatmap-cell"
                          role="cell"
                          key={`${row}-${column}`}
                          title={`${row} + ${column}: ${value}${row === column ? " index" : " co-occurrence"}`}
                          style={{
                            backgroundColor: `rgba(0,223,193,${row === column ? 0.4 : Math.min(0.76, 0.08 + value / 70)})`,
                          }}
                        >
                          {row === column ? "—" : value || "·"}
                        </span>
                      );
                    })}
                  </Fragment>
                ))}
              </div>
              <span className="heatmap-caption">
                Cell intensity reflects pair frequency ·{" "}
                {apiMode === "mock" ? "sample values" : "provider values"}
              </span>
            </div>
          ) : (
            <p>No skill co-occurrence data was returned.</p>
          )}
        </GlassEffect>
        <GlassEffect className="market-share-panel">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">
                DEMAND SHARE {apiMode === "mock" ? "· SAMPLE" : "· API"}
              </span>
              <h2>Skill mix</h2>
            </div>
          </div>
          {demandShare.length ? (
            <div className="market-share-body">
              <RingChart
                data={demandShare}
                size={190}
                strokeWidth={8}
                ringGap={5}
                baseInnerRadius={22}
                defaultValue={100}
                defaultLabel="Demand share"
              >
                {demandShare.map((item, index) => (
                  <Ring key={item.label} index={index} />
                ))}
                <RingCenter
                  defaultLabel="Skill mix"
                  formatValue={(value) => `${Math.round(value)}%`}
                />
              </RingChart>
              <RingLegend data={demandShare} />
            </div>
          ) : (
            <p>No demand-share data was returned.</p>
          )}
          <p className="panel-caption">
            {apiMode === "mock"
              ? "Fabricated category mix; not labor-market measurements."
              : "Provider-reported mix; verify the source definition."}
          </p>
        </GlassEffect>
        <GlassEffect className="salary-panel">
          <span className="eyebrow">
            SALARY BANDS {apiMode === "mock" ? "· SAMPLE" : "· API"}
          </span>
          <h2>By role</h2>
          {salaries.length ? (
            salaries.slice(0, 5).map((job) => (
              <div className="salary-row" key={job.title}>
                <span>{job.title}</span>
                <strong>{job.band}</strong>
              </div>
            ))
          ) : (
            <p>No salary-band data was returned.</p>
          )}
          <p className="panel-caption">
            {apiMode === "mock"
              ? "Currency and bands are illustrative."
              : "Currency and provider coverage depend on the configured service."}
          </p>
        </GlassEffect>
        <GlassEffect className="top-growing-panel">
          <span className="eyebrow">
            TOP GROWING SKILLS {apiMode === "mock" ? "· SAMPLE" : "· API"}
          </span>
          <h2>Growth signals</h2>
          {growing.length ? (
            growing.slice(0, 5).map((item) => (
              <div className="salary-row" key={item.name}>
                <span>{item.name}</span>
                <strong>
                  {item.growth === undefined
                    ? "API signal"
                    : `+${item.growth}%`}
                </strong>
              </div>
            ))
          ) : (
            <p>No growth data was returned.</p>
          )}
          <p className="panel-caption">
            {apiMode === "mock"
              ? "Illustrative ranking; not a measured trend."
              : "Provider-reported changes; review time window and source."}
          </p>
        </GlassEffect>
      </div>
      <Phase6MarketObservatoryWidget />
    </>
  );
}
type ReportRow = {
  id?: string;
  report_id?: string;
  title?: string;
  name?: string;
  status?: string;
  created_at?: string;
  download_url?: string;
};
const sampleReportRows: ReportRow[] = [
  {
    id: "sample-report-01",
    title: "Career readiness snapshot",
    status: "ready",
    created_at: "Sample · Today",
  },
];

export function ReportsScreen() {
  const {
    data: remoteReports,
    isLoading,
    error,
  } = useSkilloraResource<ReportRow[]>("reports", "/reports", sampleReportRows);
  const [localReports, setLocalReports] = useState<ReportRow[]>([]);
  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState(0);
  const [errorMessage, setErrorMessage] = useState("");
  const [pendingId, setPendingId] = useState("");
  const [tailorTitle, setTailorTitle] = useState("");
  const [tailorCompany, setTailorCompany] = useState("");
  const [tailorDrafts, setTailorDrafts] = useState<
    Array<{
      id: string;
      target_job_title: string;
      target_company?: string | null;
      highlighted_skills?: string[];
      missing_skills?: string[];
      ai_assisted_notes?: string[];
      edited_markdown: string;
      version?: number;
      factuality_policy?: string;
    }>
  >([]);
  const [activeDraftId, setActiveDraftId] = useState("");
  const [draftMarkdown, setDraftMarkdown] = useState("");
  const [tailoring, setTailoring] = useState(false);
  const [savingDraft, setSavingDraft] = useState(false);
  const [tailorStatus, setTailorStatus] = useState("");

  useEffect(() => {
    if (apiMode !== "live") return;
    apiRequest<
      Array<{
        id: string;
        target_job_title: string;
        target_company?: string | null;
        highlighted_skills?: string[];
        missing_skills?: string[];
        ai_assisted_notes?: string[];
        edited_markdown: string;
        version?: number;
        factuality_policy?: string;
      }>
    >("/resumes/tailored")
      .then((rows) => {
        setTailorDrafts(rows);
        if (rows[0]) {
          setActiveDraftId(rows[0].id);
          setDraftMarkdown(rows[0].edited_markdown);
        }
      })
      .catch(() => {
        /* ignore optional draft preload errors */
      });
  }, []);

  const activeDraft = tailorDrafts.find((d) => d.id === activeDraftId) ?? tailorDrafts[0];

  const handleGenerateTailored = async () => {
    if (apiMode !== "live") return;
    setTailoring(true);
    setErrorMessage("");
    setTailorStatus("");
    try {
      const created = await apiRequest<{
        id: string;
        target_job_title: string;
        target_company?: string | null;
        highlighted_skills?: string[];
        missing_skills?: string[];
        ai_assisted_notes?: string[];
        edited_markdown: string;
        version?: number;
        factuality_policy?: string;
      }>("/resumes/tailor", {
        method: "POST",
        body: JSON.stringify({
          target_job_title: tailorTitle.trim() || undefined,
          target_company: tailorCompany.trim() || undefined,
        }),
      });
      setTailorDrafts((prev) => [created, ...prev]);
      setActiveDraftId(created.id);
      setDraftMarkdown(created.edited_markdown);
      setTailorStatus(
        `Created fact-preserving draft v${created.version ?? 1} grounded in your uploaded resume.`,
      );
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Could not generate tailored resume draft.",
      );
    } finally {
      setTailoring(false);
    }
  };

  const handleSaveTailoredMarkdown = async () => {
    if (!activeDraft || apiMode !== "live") return;
    setSavingDraft(true);
    setErrorMessage("");
    setTailorStatus("");
    try {
      const updated = await apiRequest<typeof activeDraft>(
        `/resumes/tailored/${encodeURIComponent(activeDraft.id)}`,
        {
          method: "PATCH",
          body: JSON.stringify({ edited_markdown: draftMarkdown }),
        },
      );
      setTailorDrafts((prev) =>
        prev.map((d) => (d.id === updated.id ? updated : d)),
      );
      setTailorStatus("Saved edited tailored markdown.");
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Failed to save draft edits.",
      );
    } finally {
      setSavingDraft(false);
    }
  };

  const handleDownloadTailored = async (fmt: "md" | "txt") => {
    if (!activeDraft || apiMode !== "live") return;
    try {
      const blob = await apiDownload(
        `/resumes/tailored/${encodeURIComponent(activeDraft.id)}/download?fmt=${fmt}`,
      );
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `tailored_${activeDraft.target_job_title.replace(/[^a-z0-9-]+/gi, "_").toLowerCase()}.${fmt}`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Failed to download tailored draft.",
      );
    }
  };
  const reports = localReports.length ? localReports : (remoteReports ?? []);
  useEffect(() => {
    if (apiMode === "live" || !running) return;
    const timer = window.setInterval(
      () =>
        setProgress((value) => {
          if (value >= 100) {
            window.clearInterval(timer);
            setRunning(false);
            setLocalReports((current) => [
              {
                id: `sample-${Date.now()}`,
                title: "Readiness & gap report",
                status: "ready",
                created_at: `Sample · ${new Date().toLocaleDateString()}`,
              },
              ...current,
            ]);
            return 100;
          }
          return Math.min(100, value + 17);
        }),
      180,
    );
    return () => window.clearInterval(timer);
  }, [running]);
  useEffect(() => {
    if (apiMode !== "live" || !pendingId) return;
    const timer = window.setInterval(() => {
      void apiRequest<ReportRow[]>("/reports")
        .then((rows) => {
          setLocalReports(rows);
          const current = rows.find(
            (row) => (row.report_id ?? row.id) === pendingId,
          );
          if (
            current &&
            ["ready", "completed", "complete", "failed"].includes(
              (current.status ?? "").toLowerCase(),
            )
          )
            setPendingId("");
        })
        .catch((requestError: unknown) =>
          setErrorMessage(
            requestError instanceof Error
              ? requestError.message
              : "Could not refresh report history.",
          ),
        );
    }, 2500);
    return () => window.clearInterval(timer);
  }, [pendingId]);
  const generate = async () => {
    setErrorMessage("");
    setProgress(4);
    setRunning(true);
    if (apiMode === "mock") return;
    try {
      const response = await apiRequest<ReportRow>("/reports", {
        method: "POST",
        body: JSON.stringify({
          format: "pdf",
          include: ["readiness", "gaps", "roles"],
        }),
      });
      const id = response.report_id ?? response.id;
      const row = {
        ...response,
        id: id ?? `queued-${Date.now()}`,
        status: response.status ?? "queued",
        title: response.title ?? "Readiness & gap report",
        created_at: response.created_at ?? "Queued by API",
      };
      setLocalReports((current) => [row, ...current]);
      setPendingId(id ?? "");
      setProgress(100);
    } catch (requestError) {
      setErrorMessage(
        requestError instanceof Error
          ? requestError.message
          : "Report generation failed.",
      );
    } finally {
      setRunning(false);
    }
  };
  const makeSamplePdf = () => {
    const pdf = new jsPDF({ unit: "pt", format: "a4" });
    const width = pdf.internal.pageSize.getWidth();
    pdf.setFillColor(10, 10, 12);
    pdf.rect(0, 0, width, pdf.internal.pageSize.getHeight(), "F");
    pdf.setTextColor(0, 223, 193);
    pdf.setFont("helvetica", "normal");
    pdf.setFontSize(11);
    pdf.text("SKILLORA · SAMPLE REPORT", 48, 52);
    pdf.setDrawColor(46, 91, 255);
    pdf.line(48, 66, width - 48, 66);
    pdf.setTextColor(240, 240, 245);
    pdf.setFontSize(22);
    pdf.text("Career readiness snapshot", 48, 103);
    pdf.setTextColor(184, 195, 255);
    pdf.setFontSize(15);
    pdf.text(`Illustrative readiness: ${overallReadiness}%`, 48, 139);
    pdf.setTextColor(173, 174, 185);
    pdf.setFontSize(11);
    pdf.text("Compatibility indicator only—not a hiring probability.", 48, 161);
    pdf.setTextColor(0, 223, 193);
    pdf.setFontSize(13);
    pdf.text("Top sample skill gaps", 48, 204);
    pdf.setTextColor(220, 221, 228);
    pdf.setFontSize(12);
    skills
      .filter((skill) => skill.level < skill.required)
      .slice(0, 7)
      .forEach((skill, index) =>
        pdf.text(
          `${skill.name}: ${skill.level} / ${skill.required} · ${skill.criticality}`,
          55,
          231 + index * 21,
        ),
      );
    pdf.setTextColor(150, 151, 163);
    pdf.setFontSize(10);
    pdf.text(
      "All figures, roles and records in this demo are illustrative sample data.",
      48,
      430,
    );
    pdf.text(
      "No live labor-market feed, report service or hiring outcomes are connected.",
      48,
      447,
    );
    pdf.save("skillora-sample-report.pdf");
  };
  const download = async (row: ReportRow) => {
    try {
      if (apiMode === "mock") {
        makeSamplePdf();
        return;
      }
      const id = row.report_id ?? row.id;
      if (!id) throw new Error("This report has no download identifier.");
      const blob = await apiDownload(
        `/reports/${encodeURIComponent(id)}/pdf`,
      );
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${(row.title ?? row.name ?? "skillora-report").replace(/[^a-z0-9-]+/gi, "-").toLowerCase()}.pdf`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (requestError) {
      setErrorMessage(
        requestError instanceof Error
          ? requestError.message
          : "Report download failed.",
      );
    }
  };
  return (
    <>
      <PageHeading
        title="Take a snapshot of the evidence."
        eyebrow="REPORTS"
        description={
          apiMode === "mock"
            ? "Generate a local demo summary of readiness, skill gaps and role context."
            : "Request report generation from your configured API, track status, and download the returned PDF."
        }
        action={
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => void generate()}
            disabled={running}
          >
            <FileText size={14} /> {running ? "Generating…" : "Generate report"}
          </button>
        }
      />
      {running && (
        <GlassEffect className="report-progress">
          <span className="eyebrow">
            {apiMode === "mock"
              ? "BUILDING SAMPLE REPORT"
              : "QUEUING REPORT REQUEST"}
          </span>
          <strong>{apiMode === "mock" ? `${progress}%` : "…"}</strong>
          <i>
            <b style={{ width: apiMode === "mock" ? `${progress}%` : "18%" }} />
          </i>
        </GlassEffect>
      )}
      {errorMessage && (
        <p className="inline-error" role="alert">
          {errorMessage}
        </p>
      )}
      {apiMode === "live" && error && !remoteReports && (
        <p className="inline-error" role="alert">
          {error instanceof Error
            ? error.message
            : "Could not load report history."}
        </p>
      )}
      <div className="reports-layout">
        <GlassEffect className="report-history">
          <div className="panel-heading">
            <div>
              <span className="eyebrow">REPORT HISTORY</span>
              <h2>
                {apiMode === "mock"
                  ? "Generated in this browser"
                  : isLoading
                    ? "Loading reports…"
                    : "Reports from API"}
              </h2>
            </div>
          </div>
          {reports.map((report, index) => (
            <div
              className="report-item"
              key={`${report.report_id ?? report.id ?? report.title}-${index}`}
            >
              <span className="report-icon">
                <FileText size={16} />
              </span>
              <span>
                <strong>
                  {report.title ?? report.name ?? "Career report"}
                </strong>
                <small>
                  {report.status ?? "Unknown status"} ·{" "}
                  {report.created_at ?? "Date not provided"}
                </small>
              </span>
              <button
                className="download-icon"
                type="button"
                onClick={() => void download(report)}
                aria-label={`Download ${report.title ?? report.name ?? "report"}`}
                disabled={
                  apiMode === "live" &&
                  !["ready", "complete", "completed"].includes(
                    (report.status ?? "").toLowerCase(),
                  )
                }
              >
                <Download size={16} />
              </button>
            </div>
          ))}
          {!reports.length && (
            <p className="panel-caption">
              No reports have been returned or generated yet.
            </p>
          )}
        </GlassEffect>
        <GlassEffect className="report-content">
          <span className="eyebrow">REPORT INCLUDES</span>
          <h2>Decision-ready summary.</h2>
          <ul>
            <li>
              <Check size={14} /> Weighted five-dimension readiness profile
            </li>
            <li>
              <Check size={14} /> Critical and partial skill gaps
            </li>
            <li>
              <Check size={14} /> Role and market context
            </li>
            <li>
              <Check size={14} /> Explanation and data-use disclaimer
            </li>
          </ul>
          <button
            className="btn btn-ghost"
            type="button"
            onClick={() => {
              const target =
                reports[0] ??
                (apiMode === "mock" ? sampleReportRows[0] : undefined);
              if (target) void download(target);
            }}
            disabled={apiMode === "live" && !reports[0]}
          >
            <Download size={14} />{" "}
            {apiMode === "mock"
              ? "Download sample PDF"
              : "Download latest report"}
          </button>
          <p>
            {apiMode === "mock"
              ? "The local PDF is a clearly labelled sample; it is not backed by a report service."
              : pendingId
                ? `Report ${pendingId} is queued; the history refreshes until a terminal status is returned.`
                : "PDF dossiers format your real 5-D snapshot and disclaimers without invented metrics."}
          </p>
        </GlassEffect>
      </div>

      {apiMode === "live" && (
        <GlassEffect style={{ padding: "1.25rem", marginTop: "1rem" }}>
          <div className="panel-heading">
            <div>
              <span className="eyebrow">
                FACT-PRESERVING TAILORED RESUME STUDIO
              </span>
              <h2>Source-grounded resume tailoring</h2>
            </div>
            <Link href="/passport" className="btn btn-ghost">
              Skill passport <ArrowRight size={14} />
            </Link>
          </div>
          <p style={{ opacity: 0.84, fontSize: "0.9rem" }}>
            Highlights matching evidence from your uploaded resume for a target
            role without inventing metrics, fake ATS scores, or unclaimed skills.
          </p>
          {tailorStatus && (
            <p className="inline-status" role="status">
              {tailorStatus}
            </p>
          )}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
              gap: "0.65rem",
              marginTop: "0.75rem",
            }}
          >
            <input
              className="input"
              placeholder="Target role title (e.g. Senior Backend Engineer)"
              value={tailorTitle}
              onChange={(e) => setTailorTitle(e.target.value)}
            />
            <input
              className="input"
              placeholder="Target company (optional)"
              value={tailorCompany}
              onChange={(e) => setTailorCompany(e.target.value)}
            />
            <button
              type="button"
              className="btn btn-primary"
              disabled={tailoring}
              onClick={() => void handleGenerateTailored()}
            >
              <Sparkles size={14} />{" "}
              {tailoring ? "Building draft…" : "Create source-grounded draft"}
            </button>
          </div>

          {tailorDrafts.length > 0 && activeDraft && (
            <div style={{ marginTop: "1rem", display: "grid", gap: "0.75rem" }}>
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
                <select
                  className="input"
                  style={{ maxWidth: "320px" }}
                  value={activeDraft.id}
                  onChange={(e) => {
                    const picked = tailorDrafts.find((d) => d.id === e.target.value);
                    if (picked) {
                      setActiveDraftId(picked.id);
                      setDraftMarkdown(picked.edited_markdown);
                    }
                  }}
                >
                  {tailorDrafts.map((d) => (
                    <option key={d.id} value={d.id}>
                      v{d.version ?? 1} · {d.target_job_title}
                      {d.target_company ? ` (${d.target_company})` : ""}
                    </option>
                  ))}
                </select>
                <span className="chip">
                  Policy: {activeDraft.factuality_policy ?? "source_grounded"}
                </span>
              </div>

              {(activeDraft.ai_assisted_notes?.length ?? 0) > 0 && (
                <ul style={{ paddingLeft: "1.1rem", fontSize: "0.84rem", opacity: 0.85 }}>
                  {activeDraft.ai_assisted_notes?.map((note, idx) => (
                    <li key={idx}>{note}</li>
                  ))}
                </ul>
              )}

              <textarea
                aria-label="Editable tailored resume markdown"
                className="input"
                rows={12}
                style={{ width: "100%", fontFamily: "monospace", fontSize: "0.85rem" }}
                value={draftMarkdown}
                onChange={(e) => setDraftMarkdown(e.target.value)}
              />

              <div style={{ display: "flex", gap: "0.6rem", flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={savingDraft}
                  onClick={() => void handleSaveTailoredMarkdown()}
                >
                  <Check size={14} />{" "}
                  {savingDraft ? "Saving…" : "Save edited markdown"}
                </button>
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => void handleDownloadTailored("md")}
                >
                  <Download size={14} /> Download .MD
                </button>
                <button
                  type="button"
                  className="btn btn-ghost"
                  onClick={() => void handleDownloadTailored("txt")}
                >
                  <Download size={14} /> Download .TXT
                </button>
              </div>
            </div>
          )}
        </GlassEffect>
      )}
    </>
  );
}
