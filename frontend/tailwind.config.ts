import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          "var(--font-inter)",
          "Inter",
          "system-ui",
          "-apple-system",
          "BlinkMacSystemFont",
          "Segoe UI",
          "sans-serif",
        ],
        mono: [
          "var(--font-mono)",
          "JetBrains Mono",
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "monospace",
        ],
        display: ["var(--font-bebas)", "Bebas Neue", "sans-serif"],
        heading: [
          "var(--font-inter)",
          "Inter",
          "system-ui",
          "-apple-system",
          "sans-serif",
        ],
      },
      colors: {
        bg: "#0A0A0C",
        surface: {
          DEFAULT: "#111114",
          raised: "#131315",
          soft: "#1c1b1d",
          hover: "#201f21",
          strong: "#2a2a2c",
        },
        primary: "#B8C3FF",
        electric: "#2E5BFF",
        teal: "#00DFC1",
        purple: "#D0BCFF",
        amber: "#F5B544",
        coral: "#FFB4AB",
        chart: {
          1: "#2E5BFF",
          2: "#00DFC1",
          3: "#D0BCFF",
          4: "#F5B544",
          5: "#49FCDD",
        },
      },
      borderRadius: { sm: "2px", md: "6px", lg: "8px", xl: "12px" },
      boxShadow: {
        glass:
          "0 12px 40px rgba(0,0,0,.28), inset 0 1px 0 rgba(255,255,255,.05)",
      },
      transitionTimingFunction: { reveal: "cubic-bezier(0.22,1,0.36,1)" },
    },
  },
  plugins: [],
};

export default config;
