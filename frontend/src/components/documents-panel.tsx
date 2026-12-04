"use client";

import { useRef, useState } from "react";

import {
  BriefcaseIcon,
  ClipboardIcon,
  CloseIcon,
  FileIcon,
  UploadIcon,
} from "@/components/icons";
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
    <aside className="flex flex-col gap-7">
      {(error ?? loadError) && (
        <p
          role="alert"
          className="animate-pop rounded-xl bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950 dark:text-red-300"
        >
          {error ?? loadError}
        </p>
      )}

      <Section icon={<FileIcon />} title="Resume" hint="Compared against every job.">
        <DocumentList
          documents={resumes}
          icon={<FileIcon />}
          onDelete={(id) => run("resume", () => deleteDocument(id))}
        />
        {busy === "resume" ? (
          <Working label="Reading and indexing your resume…" />
        ) : (
          <UploadButton
            label={resumes.length ? "Upload a newer resume" : "Upload resume"}
            onFile={(file) => run("resume", () => uploadDocument("resume", { file }))}
          />
        )}
      </Section>

      <Section icon={<BriefcaseIcon />} title="Job postings" hint="Numbered in the order you add them.">
        <DocumentList
          documents={jobs}
          icon={<BriefcaseIcon />}
          numbered
          onDelete={(id) => run("job", () => deleteDocument(id))}
        />
        {busy === "job" ? (
          <Working label="Extracting the requirements…" />
        ) : (
          <div className="grid grid-cols-2 gap-2">
            <UploadButton
              label="Upload file"
              compact
              onFile={(file) => run("job", () => uploadDocument("job", { file }))}
            />
            <button
              type="button"
              onClick={() => setPasting((open) => !open)}
              className="flex items-center justify-center gap-2 rounded-xl border border-line px-3 py-2.5 text-sm font-medium transition hover:bg-surface-muted active:scale-[0.98]"
            >
              <ClipboardIcon className="text-base text-muted" />
              {pasting ? "Cancel" : "Paste text"}
            </button>
          </div>
        )}
        {pasting && busy !== "job" && (
          <div className="flex animate-fade-up flex-col gap-2">
            <textarea
              value={pasted}
              onChange={(event) => setPasted(event.target.value)}
              rows={6}
              placeholder="Paste the job description here"
              aria-label="Job description text"
              className="scroll-area w-full rounded-xl border border-line bg-transparent p-3 text-sm outline-none transition focus:border-accent"
            />
            <button
              type="button"
              disabled={pasted.trim().length < 50}
              onClick={addPastedJob}
              className="self-start rounded-xl bg-accent px-4 py-2 text-sm font-medium text-white transition hover:bg-accent-strong active:scale-[0.98] disabled:opacity-40"
            >
              Add posting
            </button>
          </div>
        )}
      </Section>

      <p className="text-xs leading-relaxed text-muted">
        PDF, DOCX, TXT or Markdown, up to 5 MB. Documents are sent to Claude for analysis.
      </p>
    </aside>
  );
}

function Section({
  icon,
  title,
  hint,
  children,
}: {
  icon: React.ReactNode;
  title: string;
  hint: string;
  children: React.ReactNode;
}) {
  return (
    <section className="flex flex-col gap-3">
      <div className="flex items-center gap-2.5">
        <span className="grid h-8 w-8 place-items-center rounded-lg bg-accent-soft text-base text-accent-strong">
          {icon}
        </span>
        <div>
          <h2 className="text-sm font-semibold leading-tight">{title}</h2>
          <p className="text-xs text-muted">{hint}</p>
        </div>
      </div>
      {children}
    </section>
  );
}

function DocumentList({
  documents,
  icon,
  numbered = false,
  onDelete,
}: {
  documents: DocumentSummary[];
  icon: React.ReactNode;
  numbered?: boolean;
  onDelete: (id: string) => void;
}) {
  if (documents.length === 0) return null;
  return (
    <ul className="flex flex-col gap-2">
      {documents.map((document, index) => (
        <li
          key={document.id}
          className="group flex animate-fade-up items-center gap-3 rounded-xl border border-line bg-surface-muted/60 px-3 py-2.5 transition hover:border-accent/40"
        >
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-surface text-sm font-semibold text-accent-strong shadow-sm">
            {numbered ? index + 1 : icon}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium" title={document.title}>
              {document.title}
            </p>
            <p className="text-xs text-muted">
              {document.chunk_count} {document.chunk_count === 1 ? "passage" : "passages"} indexed
            </p>
          </div>
          <button
            type="button"
            onClick={() => onDelete(document.id)}
            aria-label={`Remove ${document.title}`}
            className="grid h-7 w-7 shrink-0 place-items-center rounded-lg text-muted opacity-0 transition hover:bg-red-50 hover:text-red-600 focus-visible:opacity-100 group-hover:opacity-100 dark:hover:bg-red-950"
          >
            <CloseIcon />
          </button>
        </li>
      ))}
    </ul>
  );
}

function UploadButton({
  label,
  compact = false,
  onFile,
}: {
  label: string;
  compact?: boolean;
  onFile: (file: File) => void;
}) {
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
        onClick={() => input.current?.click()}
        className={`flex items-center justify-center gap-2 rounded-xl border border-dashed border-accent/50 bg-accent-soft/50 text-sm font-medium text-accent-strong transition hover:border-accent hover:bg-accent-soft active:scale-[0.98] ${
          compact ? "px-3 py-2.5" : "px-4 py-4"
        }`}
      >
        <UploadIcon className="text-base" />
        {label}
      </button>
    </>
  );
}

function Working({ label }: { label: string }) {
  return (
    <div role="status" className="flex animate-fade-in flex-col gap-2 rounded-xl border border-line p-3">
      <p className="text-sm text-muted">{label}</p>
      <div className="skeleton h-1.5 w-full" />
    </div>
  );
}
