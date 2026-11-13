"use client";

import {
  Children,
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
} from "react";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export type RingData = {
  label: string;
  value: number;
  maxValue: number;
  color?: string;
  weight?: number;
};
type RingContextValue = {
  data: RingData[];
  size: number;
  strokeWidth: number;
  ringGap: number;
  baseInnerRadius: number;
  hovered: number | null;
  setHovered: (index: number | null) => void;
  defaultValue: number;
  defaultLabel: string;
};
const palette = ["#2E5BFF", "#00DFC1", "#D0BCFF", "#F5B544", "#49FCDD"];
const RingContext = createContext<RingContextValue | null>(null);

export function RingChart({
  data,
  size = 280,
  strokeWidth = 12,
  ringGap = 6,
  baseInnerRadius = 56,
  hoveredIndex,
  onHoverChange,
  defaultValue,
  defaultLabel = "Overall readiness",
  children,
  className,
}: {
  data: RingData[];
  size?: number;
  strokeWidth?: number;
  ringGap?: number;
  baseInnerRadius?: number;
  hoveredIndex?: number | null;
  onHoverChange?: (index: number | null) => void;
  defaultValue?: number;
  defaultLabel?: string;
  children?: ReactNode;
  className?: string;
}) {
  const [localHovered, setLocalHovered] = useState<number | null>(null);
  const hovered = hoveredIndex === undefined ? localHovered : hoveredIndex;
  const setHovered = useCallback(
    (index: number | null) => {
      if (hoveredIndex === undefined) setLocalHovered(index);
      onHoverChange?.(index);
    },
    [hoveredIndex, onHoverChange],
  );
  const ctx = useMemo(
    () => ({
      data,
      size,
      strokeWidth,
      ringGap,
      baseInnerRadius,
      hovered,
      setHovered,
      defaultValue:
        defaultValue ??
        Math.round(
          data.reduce((sum, item) => sum + item.value, 0) /
            Math.max(data.length, 1),
        ),
      defaultLabel,
    }),
    [
      data,
      size,
      strokeWidth,
      ringGap,
      baseInnerRadius,
      hovered,
      setHovered,
      defaultValue,
      defaultLabel,
    ],
  );
  const parts = Children.toArray(children);
  const rings = parts.filter(
    (child) =>
      child &&
      typeof child === "object" &&
      "type" in child &&
      child.type === Ring,
  );
  const center = parts.filter(
    (child) =>
      child &&
      typeof child === "object" &&
      "type" in child &&
      child.type === RingCenter,
  );
  return (
    <RingContext.Provider value={ctx}>
      <div
        className={cn("ring-chart", className)}
        style={{ width: size, height: size }}
        onMouseLeave={() => setHovered(null)}
      >
        <svg
          aria-label="Interactive readiness dimensions"
          role="img"
          viewBox={`0 0 ${size} ${size}`}
          className="ring-svg"
        >
          <title>Readiness scores by dimension</title>
          {rings}
        </svg>
        <div className="ring-center">
          {center.length ? center : <RingCenter defaultLabel={defaultLabel} />}
        </div>
      </div>
    </RingContext.Provider>
  );
}

export function Ring({
  index,
  color,
  animate = true,
  showGlow = true,
  lineCap = "round",
}: {
  index: number;
  color?: string;
  animate?: boolean;
  showGlow?: boolean;
  lineCap?: "round" | "butt";
}) {
  const ctx = useContext(RingContext);
  if (!ctx) return null;
  const item = ctx.data[index];
  if (!item) return null;
  const center = ctx.size / 2;
  const radius =
    ctx.baseInnerRadius +
    index * (ctx.strokeWidth + ctx.ringGap) +
    ctx.strokeWidth / 2;
  const circumference = 2 * Math.PI * radius;
  const progress = Math.min(
    1,
    Math.max(0, item.value / Math.max(1, item.maxValue)),
  );
  const active = ctx.hovered === null || ctx.hovered === index;
  return (
    <g
      onMouseEnter={() => ctx.setHovered(index)}
      onFocus={() => ctx.setHovered(index)}
      tabIndex={0}
      role="button"
      aria-label={`${item.label}: ${item.value}%, weight ${item.weight ?? 0}%`}
      className="ring-group"
    >
      <circle
        cx={center}
        cy={center}
        r={radius}
        fill="none"
        stroke="#2a2a2c"
        strokeWidth={ctx.strokeWidth}
        opacity={active ? 0.72 : 0.35}
      />
      <circle
        cx={center}
        cy={center}
        r={radius}
        fill="none"
        stroke={color ?? item.color ?? palette[index % palette.length]}
        strokeWidth={ctx.strokeWidth}
        strokeLinecap={lineCap}
        strokeDasharray={circumference}
        strokeDashoffset={circumference * (1 - progress)}
        transform={`rotate(-90 ${center} ${center})`}
        opacity={active ? 1 : 0.25}
        className={`ring-progress${animate ? " ring-progress-animate" : ""}${showGlow && active ? " ring-glow" : ""}`}
      />
    </g>
  );
}
Ring.displayName = "Ring";

export function RingCenter({
  defaultLabel = "Overall readiness",
  formatValue = (value: number) => `${Math.round(value)}%`,
}: {
  defaultLabel?: string;
  formatValue?: (value: number) => string;
}) {
  const ctx = useContext(RingContext);
  if (!ctx) return null;
  const hoveredItem = ctx.hovered === null ? undefined : ctx.data[ctx.hovered];
  const value = hoveredItem?.value ?? ctx.defaultValue;
  const label = hoveredItem
    ? `${hoveredItem.label} · ${hoveredItem.weight ?? 0}% weight`
    : defaultLabel;
  return (
    <div className="ring-center-copy" aria-live="polite">
      <span className="ring-center-label">{label}</span>
      <strong>{formatValue(value)}</strong>
      <span className="ring-center-caption">Readiness indicator</span>
    </div>
  );
}
RingCenter.displayName = "RingCenter";

export function RingLegend({
  data,
  hoveredIndex,
  onHoverChange,
  className,
}: {
  data: RingData[];
  hoveredIndex?: number | null;
  onHoverChange?: (index: number | null) => void;
  className?: string;
}) {
  const [active, setActive] = useState<number | null>(null);
  const current = hoveredIndex === undefined ? active : hoveredIndex;
  return (
    <div className={cn("ring-legend", className)}>
      {data.map((item, index) => (
        <button
          key={item.label}
          type="button"
          className={cn("ring-legend-item", current === index && "is-active")}
          onMouseEnter={() => {
            setActive(index);
            onHoverChange?.(index);
          }}
          onMouseLeave={() => {
            setActive(null);
            onHoverChange?.(null);
          }}
          onFocus={() => {
            setActive(index);
            onHoverChange?.(index);
          }}
          onBlur={() => {
            setActive(null);
            onHoverChange?.(null);
          }}
        >
          <span
            className="ring-legend-dot"
            style={{
              background: item.color ?? palette[index % palette.length],
            }}
          />
          <span className="ring-legend-name">
            {item.label}
            <small>{item.weight ?? 0}% weight</small>
          </span>
          <span className="ring-legend-value">{item.value}%</span>
          <span className="ring-legend-track">
            <i
              style={{
                width: `${item.value}%`,
                background: item.color ?? palette[index % palette.length],
              }}
            />
          </span>
        </button>
      ))}
    </div>
  );
}
