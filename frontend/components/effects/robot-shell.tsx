"use client";

import { Robot } from "@/components/effects/robot";

export function RobotShell({
  variant = "landing",
}: {
  variant?: "landing" | "auth" | "empty";
}) {
  return <Robot variant={variant} />;
}
