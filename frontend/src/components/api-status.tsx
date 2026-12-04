"use client";

import { useEffect, useState } from "react";

import { getHealth } from "@/lib/api";

type Status = "checking" | "online" | "offline";

const LABELS: Record<Status, string> = {
  checking: "Checking API…",
  online: "API online",
  offline: "API unreachable",
};

const DOT_COLORS: Record<Status, string> = {
  checking: "bg-zinc-400",
  online: "bg-emerald-500",
  offline: "bg-red-500",
};

export function ApiStatus() {
  const [status, setStatus] = useState<Status>("checking");

  useEffect(() => {
    const controller = new AbortController();
    getHealth(controller.signal)
      .then(() => setStatus("online"))
      .catch(() => {
        if (!controller.signal.aborted) setStatus("offline");
      });
    return () => controller.abort();
  }, []);

  return (
    <span
      role="status"
      className="inline-flex shrink-0 items-center gap-2 rounded-full border border-line bg-surface px-3 py-1 text-sm text-muted shadow-sm"
    >
      <span className="relative flex h-2 w-2" aria-hidden>
        {status === "online" && (
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
        )}
        <span className={`relative inline-flex h-2 w-2 rounded-full ${DOT_COLORS[status]}`} />
      </span>
      {LABELS[status]}
    </span>
  );
}
