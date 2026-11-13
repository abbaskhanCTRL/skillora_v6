"use client";

import { useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { MatrixRain } from "@/components/effects/matrix-rain";

function MatrixLayer() {
  const [enabled, setEnabled] = useState(false);
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setEnabled(!media.matches && !document.hidden);
    update();
    media.addEventListener("change", update);
    document.addEventListener("visibilitychange", update);
    return () => {
      media.removeEventListener("change", update);
      document.removeEventListener("visibilitychange", update);
    };
  }, []);
  if (!enabled) return null;
  return (
    <div className="matrix-layer" aria-hidden="true">
      <MatrixRain transparent fixedColor="#00DFC1" fontSize={16} speed={55} />
    </div>
  );
}

export function AmbientEffects() {
  const path = usePathname();
  const landing = path === "/";
  return (
    <>
      {landing && (
        <div className="video-layer" aria-hidden="true">
          <video
            className="bg-video"
            autoPlay
            muted
            loop
            playsInline
            preload="metadata"
            poster=""
          >
            <source
              src="https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/hf_20260809_012548_ef22562c-c0ae-4816-ad9d-f8922af4e6a7.mp4"
              type="video/mp4"
            />
          </video>
        </div>
      )}
      <MatrixLayer />
      <div
        className={
          landing ? "ambient-vignette" : "ambient-vignette app-vignette"
        }
        aria-hidden="true"
      />
    </>
  );
}
