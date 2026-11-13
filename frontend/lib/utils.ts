import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatPercent(value: number) {
  return `${Math.round(value)}%`;
}

export function cxScore(values: number[]) {
  return Math.round(
    values.reduce((total, value) => total + value, 0) /
      Math.max(values.length, 1),
  );
}
