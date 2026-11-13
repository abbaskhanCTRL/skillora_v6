"use client";

import { useState } from "react";
import { Check, MessageSquarePlus } from "lucide-react";
import { GlassEffect } from "@/components/ui/glass-effect";
import { Ring, RingCenter, RingChart } from "@/components/charts/ring-chart";
import { apiMode, submitFeedback } from "@/lib/api";

export function Metric({
  label,
  value,
  suffix = "",
  detail,
  accent = "blue",
}: {
  label: string;
  value: string | number;
  suffix?: string;
  detail: string;
  accent?: string;
}) {
  return (
    <GlassEffect className={`metric-card accent-${accent}`}>
      <span>{label}</span>
      <strong>
        {value}
        <small>{suffix}</small>
      </strong>
      <em>{detail}</em>
    </GlassEffect>
  );
}

export function PageHeading({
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

export const Header = PageHeading;

export function MiniScore({
  value,
  size = 54,
  baseInnerRadius = 6,
  label = "Role fit",
}: {
  value: number;
  size?: number;
  baseInnerRadius?: number;
  label?: string;
}) {
  const data = [{ label, value, maxValue: 100, color: "#00DFC1" }];
  return (
    <div
      className="mini-score"
      role="img"
      aria-label={`${Math.round(value)}% ${label}`}
    >
      <RingChart
        data={data}
        size={size}
        strokeWidth={6}
        ringGap={3}
        baseInnerRadius={baseInnerRadius}
        defaultValue={value}
        defaultLabel={label}
      >
        <Ring index={0} animate={false} showGlow={false} />
        <RingCenter
          defaultLabel={label}
          formatValue={(score) => `${Math.round(score)}%`}
        />
      </RingChart>
    </div>
  );
}

export function FeedbackWidget({
  targetType,
  targetId,
  label = "Rate accuracy & helpfulness",
}: {
  targetType:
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
  targetId?: string;
  label?: string;
}) {
  const [rating, setRating] = useState<number>(5);
  const [category, setCategory] = useState<string>("helpful");
  const [comment, setComment] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  if (apiMode === "mock") return null;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setErrorMsg(null);
    setSavedMsg(null);
    try {
      await submitFeedback({
        target_type: targetType,
        target_id: targetId,
        rating,
        category,
        comment: comment.trim() || undefined,
      });
      setSavedMsg("Saved to governance review queue (never auto-edits global taxonomy).");
      setComment("");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not save feedback.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <GlassEffect
      className="live-resource-state"
      role="region"
      aria-label={`${targetType} quality feedback`}
    >
      <form
        onSubmit={(e) => void handleSubmit(e)}
        style={{ display: "grid", gap: "0.65rem" }}
      >
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "0.5rem",
          }}
        >
          <span className="eyebrow">
            <MessageSquarePlus size={12} /> {label}
          </span>
          <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
            <label htmlFor={`fb-cat-${targetType}`} className="sr-only">
              Feedback category
            </label>
            <select
              id={`fb-cat-${targetType}`}
              aria-label="Feedback category"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="btn btn-ghost"
              style={{ padding: "0.3rem 0.6rem", fontSize: "0.78rem" }}
            >
              <option value="helpful">Helpful</option>
              <option value="false_positive">False Positive Skill</option>
              <option value="missing_skill">Missing Skill</option>
              <option value="inaccurate">Needs Review</option>
              <option value="other">Other</option>
            </select>
            <label htmlFor={`fb-rate-${targetType}`} className="sr-only">
              Rating out of 5
            </label>
            <select
              id={`fb-rate-${targetType}`}
              aria-label="Rating out of 5"
              value={rating}
              onChange={(e) => setRating(Number(e.target.value))}
              className="btn btn-ghost"
              style={{ padding: "0.3rem 0.6rem", fontSize: "0.78rem" }}
            >
              <option value={5}>5 / 5</option>
              <option value={4}>4 / 5</option>
              <option value={3}>3 / 5</option>
              <option value={2}>2 / 5</option>
              <option value={1}>1 / 5</option>
            </select>
          </div>
        </div>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <input
            type="text"
            aria-label="Optional review comment"
            placeholder="Optional note (e.g., missed skill or irrelevant recommendation)..."
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            maxLength={400}
            style={{
              flex: "1 1 240px",
              padding: "0.45rem 0.7rem",
              borderRadius: "8px",
              border: "1px solid rgba(255,255,255,0.14)",
              background: "rgba(10, 12, 16, 0.55)",
              color: "inherit",
              fontSize: "0.84rem",
            }}
          />
          <button
            type="submit"
            className="btn btn-ghost"
            disabled={submitting}
            aria-label="Submit review feedback"
          >
            <Check size={14} /> {submitting ? "Saving..." : "Submit Feedback"}
          </button>
        </div>
        {savedMsg && (
          <small role="status" style={{ color: "#00DFC1" }}>
            {savedMsg}
          </small>
        )}
        {errorMsg && (
          <small role="alert" style={{ color: "#FF6B8A" }}>
            {errorMsg}
          </small>
        )}
      </form>
    </GlassEffect>
  );
}
