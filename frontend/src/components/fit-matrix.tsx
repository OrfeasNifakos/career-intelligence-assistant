"use client";

import { useState } from "react";

import {
  getFitReport,
  type DocumentSummary,
  type FitReport,
  type FitStatus,
  type RequirementFit,
} from "@/lib/api";

type Entry = { state: "loading" } | { state: "ready"; report: FitReport } | { state: "error"; message: string };

const STATUS: Record<FitStatus, { label: string; badge: string; bar: string }> = {
  met: {
    label: "Met",
    badge: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300",
    bar: "bg-emerald-500",
  },
  partial: {
    label: "Partial",
    badge: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300",
    bar: "bg-amber-400",
  },
  missing: {
    label: "Missing",
    badge: "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300",
    bar: "bg-red-400",
  },
};

const STATUS_ORDER: FitStatus[] = ["met", "partial", "missing"];

type Props = { jobs: DocumentSummary[]; resume: DocumentSummary | undefined };

/**
 * Reports are kept per resume-and-job pair, so changing the resume starts fresh while
 * adding or removing a job keeps the reports already computed.
 */
export function FitMatrix({ jobs, resume }: Props) {
  const [entries, setEntries] = useState<Record<string, Entry>>({});
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const keyFor = (jobId: string) => `${resume?.id}:${jobId}`;
  const selected = jobs.find((job) => job.id === selectedId) ?? jobs[0];

  async function analyse(jobId: string) {
    const key = keyFor(jobId);
    setEntries((current) => ({ ...current, [key]: { state: "loading" } }));
    try {
      const report = await getFitReport(jobId);
      setEntries((current) => ({ ...current, [key]: { state: "ready", report } }));
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "The analysis failed.";
      setEntries((current) => ({ ...current, [key]: { state: "error", message } }));
    }
  }

  function analyseAll() {
    for (const job of jobs) {
      if (entries[keyFor(job.id)]?.state !== "ready") void analyse(job.id);
    }
  }

  if (!resume || jobs.length === 0) {
    return (
      <p className="py-10 text-lg text-zinc-600 dark:text-zinc-400">
        Add a resume and at least one job posting to see how they match.
      </p>
    );
  }

  const entry = selected ? entries[keyFor(selected.id)] : undefined;
  const pending = jobs.filter((job) => entries[keyFor(job.id)]?.state !== "ready").length;

  return (
    <section className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto pr-1">
      <div className="flex flex-wrap items-stretch gap-2">
        {jobs.map((job, index) => (
          <JobCard
            key={job.id}
            number={index + 1}
            job={job}
            entry={entries[keyFor(job.id)]}
            active={job.id === selected?.id}
            onSelect={() => setSelectedId(job.id)}
          />
        ))}
        {jobs.length > 1 && pending > 0 && (
          <button
            type="button"
            onClick={analyseAll}
            className="rounded-xl border border-dashed border-black/20 px-4 text-sm hover:bg-black/5 dark:border-white/25 dark:hover:bg-white/10"
          >
            Compare all jobs
          </button>
        )}
      </div>

      {selected && !entry && (
        <div className="flex flex-col items-start gap-3 py-6">
          <p className="text-zinc-600 dark:text-zinc-400">
            Check each requirement of <strong>{selected.title}</strong> against {resume.title}. This
            takes a few seconds.
          </p>
          <button
            type="button"
            onClick={() => analyse(selected.id)}
            className="rounded-xl bg-emerald-600 px-5 py-2.5 font-medium text-white hover:bg-emerald-700"
          >
            Analyse fit
          </button>
        </div>
      )}
      {entry?.state === "loading" && (
        <p className="animate-pulse py-6 text-zinc-500">Checking each requirement against the resume…</p>
      )}
      {entry?.state === "error" && selected && (
        <div role="alert" className="flex flex-col items-start gap-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">
          {entry.message}
          <button type="button" onClick={() => analyse(selected.id)} className="underline">
            Try again
          </button>
        </div>
      )}
      {entry?.state === "ready" && <Report report={entry.report} />}
    </section>
  );
}

function JobCard({
  number,
  job,
  entry,
  active,
  onSelect,
}: {
  number: number;
  job: DocumentSummary;
  entry: Entry | undefined;
  active: boolean;
  onSelect: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onSelect}
      aria-pressed={active}
      className={`flex min-w-40 max-w-64 flex-col items-start gap-1 rounded-xl border px-4 py-3 text-left ${
        active
          ? "border-emerald-600 bg-emerald-50 dark:bg-emerald-950"
          : "border-black/10 hover:bg-black/5 dark:border-white/15 dark:hover:bg-white/10"
      }`}
    >
      <span className="w-full truncate text-sm font-medium" title={job.title}>
        <span className="text-emerald-600">#{number}</span> {job.title}
      </span>
      <span className="text-2xl font-semibold tabular-nums">
        {entry?.state === "ready" ? `${entry.report.score}%` : entry?.state === "loading" ? "…" : "–"}
      </span>
      <span className="text-xs text-zinc-500">
        {entry?.state === "ready" ? "fit score" : entry?.state === "error" ? "failed" : "not analysed"}
      </span>
    </button>
  );
}

function Report({ report }: { report: FitReport }) {
  const counts = Object.fromEntries(
    STATUS_ORDER.map((status) => [status, report.items.filter((item) => item.status === status).length]),
  ) as Record<FitStatus, number>;
  const groups = [
    { title: "Must have", items: report.items.filter((item) => item.requirement.priority === "must_have") },
    { title: "Nice to have", items: report.items.filter((item) => item.requirement.priority === "nice_to_have") },
  ].filter((group) => group.items.length > 0);

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-3">
        <p className="text-zinc-700 dark:text-zinc-300">{report.summary}</p>
        {report.items.length > 0 && (
          <>
            <div className="flex h-2 overflow-hidden rounded-full" role="img" aria-label={`${counts.met} met, ${counts.partial} partial, ${counts.missing} missing`}>
              {STATUS_ORDER.map((status) => (
                <div key={status} className={STATUS[status].bar} style={{ flexGrow: counts[status] }} />
              ))}
            </div>
            <p className="text-sm text-zinc-500">
              {counts.met} met · {counts.partial} partial · {counts.missing} missing. Must-haves count
              double in the score.
            </p>
          </>
        )}
      </div>

      {groups.map((group) => (
        <div key={group.title} className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">
            {group.title} ({group.items.length})
          </h3>
          <ul className="flex flex-col divide-y divide-black/10 rounded-xl border border-black/10 dark:divide-white/15 dark:border-white/15">
            {group.items.map((item, index) => (
              <Row key={index} item={item} />
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

function Row({ item }: { item: RequirementFit }) {
  const status = STATUS[item.status];
  return (
    <li className="grid gap-x-4 gap-y-1 px-4 py-3 sm:grid-cols-[5.5rem_1fr]">
      <span className={`h-fit w-fit rounded-full px-2.5 py-0.5 text-xs font-semibold ${status.badge}`}>
        {status.label}
      </span>
      <div className="flex min-w-0 flex-col gap-1">
        <p className="font-medium">{item.requirement.text}</p>
        <p className="text-sm text-zinc-600 dark:text-zinc-400">{item.rationale}</p>
        {item.evidence.map((evidence, index) => (
          <blockquote
            key={index}
            className="mt-1 border-l-2 border-emerald-500 pl-3 text-sm text-zinc-600 dark:text-zinc-400"
          >
            <span className="text-xs font-medium uppercase tracking-wide text-zinc-500">{evidence.section}</span>
            <span className="block whitespace-pre-wrap">{evidence.text}</span>
          </blockquote>
        ))}
      </div>
    </li>
  );
}
