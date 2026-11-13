"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Check, X } from "lucide-react";
import { useUiStore } from "@/lib/store";

type ApiErrorDetail = {
  status?: number;
  retryAfter?: number;
  message?: string;
};

export function ApiToast() {
  const toast = useUiStore((state) => state.toast);
  const showToast = useUiStore((state) => state.showToast);
  const dismissToast = useUiStore((state) => state.dismissToast);
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    const onError = (event: Event) => {
      const detail = (event as CustomEvent<ApiErrorDetail>).detail ?? {};
      const retryAfter = Math.max(0, Number(detail.retryAfter) || 0);
      const lifetime = Math.max(6, retryAfter + 2) * 1000;
      showToast({
        message: detail.message || "The request could not be completed.",
        status: Number(detail.status) || 0,
        retryAfter,
        expiresAt: Date.now() + lifetime,
      });
    };
    window.addEventListener("skillora:api-error", onError);
    return () => window.removeEventListener("skillora:api-error", onError);
  }, [showToast]);
  useEffect(() => {
    if (!toast) return;
    const timer = window.setInterval(() => {
      const tick = Date.now();
      setNow(tick);
      if (tick >= toast.expiresAt) dismissToast(toast.id);
    }, 500);
    return () => window.clearInterval(timer);
  }, [toast, dismissToast]);
  if (!toast) return null;
  const seconds = Math.max(0, Math.ceil((toast.expiresAt - now) / 1000));
  return (
    <div
      className={`api-toast ${toast.status === 429 ? "is-warning" : toast.status === 0 ? "is-offline" : "is-error"}`}
      role="status"
      aria-live="polite"
    >
      <span className="api-toast-icon">
        {toast.status === 429 ? (
          <AlertTriangle size={16} />
        ) : toast.status === 0 ? (
          <AlertTriangle size={16} />
        ) : (
          <Check size={16} />
        )}
      </span>
      <span>
        {toast.message}
        {toast.status === 429 && toast.retryAfter > 0 && (
          <small>Retry in {Math.min(seconds, toast.retryAfter)}s</small>
        )}
      </span>
      <button
        type="button"
        onClick={() => dismissToast(toast.id)}
        aria-label="Dismiss notification"
      >
        <X size={15} />
      </button>
    </div>
  );
}
