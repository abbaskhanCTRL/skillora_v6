import type { HTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/utils";

export function GlassEffect({
  className,
  children,
  ...props
}: HTMLAttributes<HTMLDivElement> & { children: ReactNode }) {
  return (
    <div className={cn("glass-effect", className)} {...props}>
      {children}
    </div>
  );
}

export function GlassDistortionFilter() {
  return (
    <svg aria-hidden="true" className="glass-filter-defs" focusable="false">
      <filter
        id="glass-distortion"
        x="-15%"
        y="-15%"
        width="130%"
        height="130%"
      >
        <feTurbulence
          type="fractalNoise"
          baseFrequency="0.012 0.018"
          numOctaves="2"
          seed="8"
          result="noise"
        />
        <feDisplacementMap
          in="SourceGraphic"
          in2="noise"
          scale="3"
          xChannelSelector="R"
          yChannelSelector="G"
        />
      </filter>
    </svg>
  );
}
