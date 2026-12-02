"use client";

import { useCallback, useEffect, useState } from "react";

import { Chat } from "@/components/chat";
import { DocumentsPanel } from "@/components/documents-panel";
import { listDocuments, type DocumentSummary } from "@/lib/api";

const API_UNREACHABLE = "Could not reach the API. Is the backend running?";

export function Workspace() {
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);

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

  const hasResume = documents.some((document) => document.kind === "resume");
  const hasJob = documents.some((document) => document.kind === "job");

  return (
    <div className="grid min-h-0 flex-1 gap-8 md:grid-cols-[18rem_1fr]">
      <DocumentsPanel documents={documents} loadError={loadError} onChanged={refresh} />
      <Chat ready={hasResume && hasJob} />
    </div>
  );
}
