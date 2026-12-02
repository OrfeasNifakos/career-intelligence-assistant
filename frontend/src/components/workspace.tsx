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

  return (
    <div className="grid min-h-0 flex-1 gap-8 md:grid-cols-[18rem_1fr]">
      <DocumentsPanel documents={documents} loadError={loadError} onChanged={refresh} />
      <div className="flex min-h-0 flex-col gap-4">
        <div role="tablist" className="flex gap-1 self-start rounded-xl bg-black/5 p-1 dark:bg-white/10">
          {VIEWS.map((item) => (
            <button
              key={item.id}
              role="tab"
              type="button"
              aria-selected={view === item.id}
              onClick={() => setView(item.id)}
              className={`rounded-lg px-4 py-1.5 text-sm font-medium ${
                view === item.id ? "bg-background shadow-sm" : "text-zinc-500 hover:text-foreground"
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
        {/* Both stay mounted so switching tabs keeps the conversation and the reports. */}
        <div className={view === "fit" ? "flex min-h-0 flex-1 flex-col" : "hidden"}>
          <FitMatrix jobs={jobs} resume={resume} />
        </div>
        <div className={view === "chat" ? "flex min-h-0 flex-1 flex-col" : "hidden"}>
          <Chat ready={Boolean(resume) && jobs.length > 0} />
        </div>
      </div>
    </div>
  );
}
