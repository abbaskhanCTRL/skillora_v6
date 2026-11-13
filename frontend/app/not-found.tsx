import Link from "next/link";
import { ArrowLeft, ArrowUpRight } from "lucide-react";
import { Robot } from "@/components/effects/robot";

export default function NotFound() {
  return (
    <main id="main-content" className="error-page">
      <Robot variant="empty" />
      <span className="eyebrow">
        <i /> SIGNAL NOT FOUND
      </span>
      <h1>
        404<span> / 04</span>
      </h1>
      <p>
        This path doesn’t resolve to a Skillora page. Return to the home screen
        or open your workspace.
      </p>
      <div>
        <Link href="/" className="btn btn-ghost">
          <ArrowLeft size={15} /> Home
        </Link>
        <Link href="/dashboard" className="btn btn-primary">
          Dashboard <ArrowUpRight size={15} />
        </Link>
      </div>
    </main>
  );
}
