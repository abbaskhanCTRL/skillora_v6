"use client";

import { ArrowLeft, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useEffect } from "react";
import { Robot } from "@/components/effects/robot";

export default function ErrorBoundary({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    console.error("Skillora route error:", error.digest ?? error.message);
  }, [error]);
  return (
    <main className="error-page" id="main-content">
      <Robot variant="empty" />
      <span className="eyebrow">
        <i />
        SAMPLE WORKSPACE ERROR
      </span>
      <h1>
        500<span> / RETRY</span>
      </h1>
      <p>
        The current view failed to load. Your sample data remains untouched;
        retry or return to the overview.
      </p>
      <div>
        <button className="btn btn-primary" type="button" onClick={reset}>
          <RotateCcw size={14} />
          Try this view again
        </button>
        <Link className="btn btn-ghost" href="/dashboard">
          <ArrowLeft size={14} />
          Go to overview
        </Link>
      </div>
    </main>
  );
}
