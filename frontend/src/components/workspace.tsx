"use client";

import { useCallback, useEffect, useState } from "react";

import { Chat } from "@/components/chat";
import { DocumentsPanel } from "@/components/documents-panel";
import { FitMatrix } from "@/components/fit-matrix";
import { listDocuments, type DocumentSummary } from "@/lib/api";

const API_UNREACHABLE = "Could not reach the API. Is the backend running?";

const VIEWS = [
  { id: "fit", label: "Fit matrix" },
  { id: "chat", label: "Chat" },
] as const;

type View = (typeof VIEWS)[number]["id"];

const CARD = "rounded-2xl border border-line bg-surface shadow-sm";

export function Workspace() {
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [view, setView] = useState<View>("fit");

  const refresh = useCallback(async () => {
    try {
      setDocuments(await listDocuments());
      setLoadError(null);
    } catch {
      setLoadError(API_UNREACHABLE);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    listDocuments(controller.signal)
      .then(setDocuments)
      .catch(() => {
        if (!controller.signal.aborted) setLoadError(API_UNREACHABLE);
      });
    return () => controller.abort();
  }, []);

  const jobs = documents.filter((document) => document.kind === "job");
  // The API compares against the most recently uploaded resume; mirror that here.
  const resume = documents.filter((document) => document.kind === "resume").at(-1);
  const activeIndex = VIEWS.findIndex((item) => item.id === view);

  return (
    <div className="grid min-h-0 flex-1 gap-5 md:grid-cols-[20rem_1fr]">
      <div className={`${CARD} scroll-area animate-fade-up overflow-y-auto p-5`}>
        <DocumentsPanel documents={documents} loadError={loadError} onChanged={refresh} />
      </div>

      <div
        className={`${CARD} flex min-h-0 animate-fade-up flex-col gap-4 p-5`}
        style={{ animationDelay: "80ms" }}
      >
        <div
          role="tablist"
          className="relative grid w-fit grid-cols-2 self-start rounded-xl bg-surface-muted p-1"
        >
          {/* The highlight slides between tabs instead of jumping. */}
          <span
            aria-hidden
            className="absolute inset-y-1 left-1 w-[calc(50%-0.25rem)] rounded-lg bg-surface shadow-sm transition-transform duration-300 ease-out"
            style={{ transform: `translateX(${activeIndex * 100}%)` }}
          />
          {VIEWS.map((item) => (
            <button
              key={item.id}
              role="tab"
              type="button"
              aria-selected={view === item.id}
              onClick={() => setView(item.id)}
              className={`relative z-10 rounded-lg px-5 py-1.5 text-sm font-medium transition-colors ${
                view === item.id ? "text-foreground" : "text-muted hover:text-foreground"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>

        {/* Both stay mounted so switching tabs keeps the conversation and the reports. */}
        <div className={view === "fit" ? "flex min-h-0 flex-1 animate-fade-in flex-col" : "hidden"}>
          <FitMatrix jobs={jobs} resume={resume} />
        </div>
        <div className={view === "chat" ? "flex min-h-0 flex-1 animate-fade-in flex-col" : "hidden"}>
          <Chat ready={Boolean(resume) && jobs.length > 0} />
        </div>
      </div>
    </div>
  );
}
