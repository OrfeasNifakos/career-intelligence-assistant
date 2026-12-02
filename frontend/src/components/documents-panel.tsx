"use client";

import { useRef, useState } from "react";

import { deleteDocument, uploadDocument, type DocumentKind, type DocumentSummary } from "@/lib/api";

const ACCEPT = ".pdf,.docx,.txt,.md";

type Props = {
  documents: DocumentSummary[];
  loadError: string | null;
  onChanged: () => Promise<void>;
};

export function DocumentsPanel({ documents, loadError, onChanged }: Props) {
  const [busy, setBusy] = useState<DocumentKind | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pasting, setPasting] = useState(false);
  const [pasted, setPasted] = useState("");

  const resumes = documents.filter((document) => document.kind === "resume");
  const jobs = documents.filter((document) => document.kind === "job");

  async function run(kind: DocumentKind, action: () => Promise<void>) {
    setBusy(kind);
    setError(null);
    try {
      await action();
      await onChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Something went wrong.");
    } finally {
      setBusy(null);
    }
  }

  async function addPastedJob() {
    await run("job", () => uploadDocument("job", { text: pasted }));
    setPasted("");
    setPasting(false);
  }

  return (
    <aside className="flex flex-col gap-6">
      {(error ?? loadError) && (
        <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">
          {error ?? loadError}
        </p>
      )}

      <Section title="Resume" hint="One resume is compared against every job.">
        <DocumentList documents={resumes} onDelete={(id) => run("resume", () => deleteDocument(id))} />
        <UploadButton
          label={resumes.length ? "Add another resume" : "Upload resume"}
          busy={busy === "resume"}
          onFile={(file) => run("resume", () => uploadDocument("resume", { file }))}
        />
      </Section>

      <Section title="Job postings" hint="Numbered in the order you add them.">
        <DocumentList documents={jobs} numbered onDelete={(id) => run("job", () => deleteDocument(id))} />
        <div className="flex flex-wrap gap-2">
          <UploadButton
            label="Upload posting"
            busy={busy === "job"}
            onFile={(file) => run("job", () => uploadDocument("job", { file }))}
          />
          <button
            type="button"
            onClick={() => setPasting((open) => !open)}
            className="rounded-lg border border-black/10 px-3 py-1.5 text-sm hover:bg-black/5 dark:border-white/15 dark:hover:bg-white/10"
          >
            {pasting ? "Cancel" : "Paste text"}
          </button>
        </div>
        {pasting && (
          <div className="flex flex-col gap-2">
            <textarea
              value={pasted}
              onChange={(event) => setPasted(event.target.value)}
              rows={6}
              placeholder="Paste the job description here"
              aria-label="Job description text"
              className="w-full rounded-lg border border-black/10 bg-transparent p-2 text-sm dark:border-white/15"
            />
            <button
              type="button"
              disabled={pasted.trim().length < 50 || busy === "job"}
              onClick={addPastedJob}
              className="self-start rounded-lg bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {busy === "job" ? "Analysing…" : "Add posting"}
            </button>
          </div>
        )}
      </Section>
    </aside>
  );
}

function Section({ title, hint, children }: { title: string; hint: string; children: React.ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <div>
        <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">{title}</h2>
        <p className="text-xs text-zinc-500">{hint}</p>
      </div>
      {children}
    </section>
  );
}

function DocumentList({
  documents,
  numbered = false,
  onDelete,
}: {
  documents: DocumentSummary[];
  numbered?: boolean;
  onDelete: (id: string) => void;
}) {
  if (documents.length === 0) return <p className="text-sm text-zinc-500">Nothing added yet.</p>;
  return (
    <ul className="flex flex-col gap-2">
      {documents.map((document, index) => (
        <li
          key={document.id}
          className="flex items-start justify-between gap-2 rounded-lg border border-black/10 px-3 py-2 dark:border-white/15"
        >
          <div className="min-w-0">
            <p className="truncate text-sm font-medium" title={document.title}>
              {numbered && <span className="text-emerald-600">#{index + 1} </span>}
              {document.title}
            </p>
            <p className="text-xs text-zinc-500">{document.chunk_count} {document.chunk_count === 1 ? "passage" : "passages"} indexed</p>
          </div>
          <button
            type="button"
            onClick={() => onDelete(document.id)}
            aria-label={`Remove ${document.title}`}
            className="shrink-0 rounded px-1.5 text-zinc-400 hover:bg-black/5 hover:text-red-600 dark:hover:bg-white/10"
          >
            ×
          </button>
        </li>
      ))}
    </ul>
  );
}

function UploadButton({ label, busy, onFile }: { label: string; busy: boolean; onFile: (file: File) => void }) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <input
        ref={input}
        type="file"
        accept={ACCEPT}
        className="hidden"
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (file) onFile(file);
          event.target.value = "";
        }}
      />
      <button
        type="button"
        disabled={busy}
        onClick={() => input.current?.click()}
        className="self-start rounded-lg bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
      >
        {busy ? "Analysing…" : label}
      </button>
    </>
  );
}
