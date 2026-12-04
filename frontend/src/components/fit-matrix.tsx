"use client";

import { useEffect, useState } from "react";

import { CheckIcon, CloseIcon, MinusIcon, SparkIcon } from "@/components/icons";
import {
  getFitReport,
  type DocumentSummary,
  type FitReport,
  type FitStatus,
  type RequirementFit,
} from "@/lib/api";

type Entry =
  | { state: "loading" }
  | { state: "ready"; report: FitReport }
  | { state: "error"; message: string };

const STATUS: Record<
  FitStatus,
  { label: string; badge: string; bar: string; icon: React.ReactNode }
> = {
  met: {
    label: "Met",
    badge: "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300",
    bar: "bg-emerald-500",
    icon: <CheckIcon />,
  },
  partial: {
    label: "Partial",
    badge: "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300",
    bar: "bg-amber-400",
    icon: <MinusIcon />,
  },
  missing: {
    label: "Missing",
    badge: "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300",
    bar: "bg-red-400",
    icon: <CloseIcon />,
  },
};

const STATUS_ORDER: FitStatus[] = ["met", "partial", "missing"];

function scoreColor(score: number): string {
  if (score >= 70) return "text-emerald-500";
  if (score >= 40) return "text-amber-500";
  return "text-red-500";
}

/** Count from zero up to `target`, easing out, so a score lands instead of appearing. */
function useCountUp(target: number, durationMs = 900): number {
  const [value, setValue] = useState(0);
  useEffect(() => {
    let frame = 0;
    const started = performance.now();
    const tick = (now: number) => {
      const progress = Math.min(1, (now - started) / durationMs);
      setValue(Math.round(target * (1 - (1 - progress) ** 3)));
      if (progress < 1) frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [target, durationMs]);
  return value;
}

function ScoreRing({ score, size }: { score: number; size: number }) {
  const shown = useCountUp(score);
  const radius = 42;
  const length = 2 * Math.PI * radius;
  return (
    <div
      className={`relative shrink-0 ${scoreColor(score)}`}
      style={{ width: size, height: size }}
      role="img"
      aria-label={`Fit score ${score} percent`}
    >
      <svg viewBox="0 0 100 100" className="-rotate-90">
        <circle cx="50" cy="50" r={radius} fill="none" strokeWidth="9" className="stroke-line" />
        <circle
          cx="50"
          cy="50"
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth="9"
          strokeLinecap="round"
          strokeDasharray={length}
          strokeDashoffset={length * (1 - score / 100)}
          className="animate-ring"
          style={{ "--ring-length": length } as React.CSSProperties}
        />
      </svg>
      <span
        className="absolute inset-0 grid place-items-center font-semibold tabular-nums text-foreground"
        style={{ fontSize: size * 0.27 }}
      >
        {shown}
      </span>
    </div>
  );
}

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
      const state = entries[keyFor(job.id)]?.state;
      if (state !== "ready" && state !== "loading") void analyse(job.id);
    }
  }

  if (!resume || jobs.length === 0) return <GettingStarted hasResume={Boolean(resume)} />;

  const entry = selected ? entries[keyFor(selected.id)] : undefined;
  const pending = jobs.filter((job) => !entries[keyFor(job.id)]).length;

  return (
    <section className="scroll-area flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto pr-1">
      <div className="flex flex-wrap items-stretch gap-3">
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
            className="flex items-center gap-2 rounded-2xl border border-dashed border-line px-4 text-sm font-medium text-muted transition hover:border-accent hover:text-accent-strong active:scale-[0.98]"
          >
            <SparkIcon className="text-base" />
            Compare all jobs
          </button>
        )}
      </div>

      {selected && !entry && (
        <div className="flex animate-fade-up flex-col items-center gap-4 rounded-2xl border border-dashed border-line px-6 py-12 text-center">
          <span className="grid h-12 w-12 place-items-center rounded-2xl bg-accent-soft text-2xl text-accent-strong">
            <SparkIcon />
          </span>
          <p className="max-w-md text-muted">
            Check every requirement of{" "}
            <strong className="font-semibold text-foreground">{selected.title}</strong> against{" "}
            {resume.title}. It takes about half a minute.
          </p>
          <button
            type="button"
            onClick={() => analyse(selected.id)}
            className="rounded-xl bg-accent px-6 py-2.5 font-medium text-white shadow-sm transition hover:bg-accent-strong active:scale-[0.98]"
          >
            Analyse fit
          </button>
        </div>
      )}
      {entry?.state === "loading" && <ReportSkeleton />}
      {entry?.state === "error" && selected && (
        <div
          role="alert"
          className="flex animate-pop flex-col items-start gap-2 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700 dark:bg-red-950 dark:text-red-300"
        >
          {entry.message}
          <button type="button" onClick={() => analyse(selected.id)} className="font-medium underline">
            Try again
          </button>
        </div>
      )}
      {/* Keyed by job so the entrance animation replays when another job is selected. */}
      {entry?.state === "ready" && <Report key={entry.report.job_id} report={entry.report} />}
    </section>
  );
}

function GettingStarted({ hasResume }: { hasResume: boolean }) {
  const steps = [
    { title: "Upload your resume", done: hasResume },
    { title: "Add one or more job postings", done: false },
    { title: "Analyse the fit and ask questions", done: false },
  ];
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-6 py-10 text-center">
      <span className="grid h-14 w-14 animate-pop place-items-center rounded-2xl bg-accent-soft text-3xl text-accent-strong">
        <SparkIcon />
      </span>
      <div>
        <h2 className="text-xl font-semibold tracking-tight">See where you stand, requirement by requirement</h2>
        <p className="mt-1 text-muted">Three steps, starting in the panel on the left.</p>
      </div>
      <ol className="flex w-full max-w-sm flex-col gap-2 text-left">
        {steps.map((step, index) => (
          <li
            key={step.title}
            className="flex animate-fade-up items-center gap-3 rounded-xl border border-line px-4 py-3"
            style={{ animationDelay: `${120 + index * 90}ms` }}
          >
            <span
              className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-sm font-semibold ${
                step.done ? "bg-accent text-white" : "bg-surface-muted text-muted"
              }`}
            >
              {step.done ? <CheckIcon /> : index + 1}
            </span>
            <span className={step.done ? "text-muted line-through" : ""}>{step.title}</span>
          </li>
        ))}
      </ol>
    </div>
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
      className={`flex min-w-52 max-w-72 flex-1 items-center gap-3 rounded-2xl border px-4 py-3 text-left transition duration-200 hover:-translate-y-0.5 hover:shadow-md active:translate-y-0 ${
        active ? "border-accent bg-accent-soft shadow-sm" : "border-line bg-surface"
      }`}
    >
      {entry?.state === "ready" ? (
        <ScoreRing score={entry.report.score} size={52} />
      ) : entry?.state === "loading" ? (
        <span className="skeleton h-[52px] w-[52px] shrink-0 !rounded-full" />
      ) : (
        <span className="grid h-[52px] w-[52px] shrink-0 place-items-center rounded-full border-2 border-dashed border-line text-sm font-semibold text-muted">
          #{number}
        </span>
      )}
      <span className="min-w-0">
        <span className="block truncate text-sm font-semibold" title={job.title}>
          {job.title}
        </span>
        <span className="text-xs text-muted">
          {entry?.state === "ready"
            ? `Job #${number} · fit score`
            : entry?.state === "loading"
              ? "Analysing…"
              : entry?.state === "error"
                ? "Analysis failed"
                : `Job #${number} · not analysed`}
        </span>
      </span>
    </button>
  );
}

function ReportSkeleton() {
  return (
    <div role="status" aria-label="Analysing fit" className="flex animate-fade-in flex-col gap-4">
      <div className="flex items-center gap-5 rounded-2xl border border-line p-5">
        <span className="skeleton h-24 w-24 shrink-0 !rounded-full" />
        <div className="flex flex-1 flex-col gap-2.5">
          <span className="skeleton h-4 w-11/12" />
          <span className="skeleton h-4 w-9/12" />
          <span className="skeleton h-2 w-full" />
        </div>
      </div>
      {[0, 1, 2, 3, 4].map((row) => (
        <div key={row} className="flex gap-4 rounded-xl border border-line p-4">
          <span className="skeleton h-6 w-20 shrink-0 !rounded-full" />
          <div className="flex flex-1 flex-col gap-2">
            <span className="skeleton h-4 w-8/12" />
            <span className="skeleton h-3 w-10/12" />
          </div>
        </div>
      ))}
      <p className="text-center text-sm text-muted">Checking each requirement against the resume…</p>
    </div>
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
  let rowIndex = 0;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex animate-fade-up flex-col gap-5 rounded-2xl border border-line bg-surface-muted/50 p-5 sm:flex-row sm:items-center">
        <ScoreRing score={report.score} size={104} />
        <div className="flex min-w-0 flex-1 flex-col gap-3">
          <p className="leading-relaxed">{report.summary}</p>
          {report.items.length > 0 && (
            <>
              <div
                className="flex h-2 origin-left animate-grow gap-0.5 overflow-hidden rounded-full"
                role="img"
                aria-label={`${counts.met} met, ${counts.partial} partial, ${counts.missing} missing`}
              >
                {STATUS_ORDER.map((status) => (
                  <div key={status} className={STATUS[status].bar} style={{ flexGrow: counts[status] }} />
                ))}
              </div>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
                {STATUS_ORDER.map((status) => (
                  <span key={status} className="inline-flex items-center gap-1.5">
                    <span className={`h-2 w-2 rounded-full ${STATUS[status].bar}`} />
                    {counts[status]} {STATUS[status].label.toLowerCase()}
                  </span>
                ))}
                <span>Must-haves count double.</span>
              </div>
            </>
          )}
        </div>
      </div>

      {groups.map((group) => (
        <div key={group.title} className="flex flex-col gap-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-muted">
            {group.title} · {group.items.length}
          </h3>
          <ul className="flex flex-col gap-2">
            {group.items.map((item, index) => (
              <Row key={index} item={item} order={rowIndex++} />
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

function Row({ item, order }: { item: RequirementFit; order: number }) {
  const status = STATUS[item.status];
  return (
    <li
      className="grid animate-fade-up gap-x-4 gap-y-2 rounded-xl border border-line bg-surface px-4 py-3 transition hover:border-accent/40 hover:shadow-sm sm:grid-cols-[6.5rem_1fr]"
      // Rows arrive one after another; the delay is capped so long lists do not drag.
      style={{ animationDelay: `${Math.min(order, 12) * 45}ms` }}
    >
      <span
        className={`inline-flex h-fit w-fit items-center gap-1 rounded-full px-2.5 py-1 text-xs font-semibold ${status.badge}`}
      >
        {status.icon}
        {status.label}
      </span>
      <div className="flex min-w-0 flex-col gap-1">
        <p className="font-medium">{item.requirement.text}</p>
        <p className="text-sm text-muted">{item.rationale}</p>
        {item.evidence.length > 0 && (
          // Passages can be a whole resume section, so they stay folded until asked for.
          <details className="group/evidence mt-1 text-sm">
            <summary className="flex w-fit cursor-pointer list-none items-center gap-1.5 rounded-lg px-2 py-1 font-medium text-accent-strong transition hover:bg-accent-soft [&::-webkit-details-marker]:hidden">
              <span className="transition-transform group-open/evidence:rotate-90" aria-hidden>
                ›
              </span>
              Evidence from {[...new Set(item.evidence.map((evidence) => evidence.section))].join(", ")}
            </summary>
            <div className="mt-1.5 flex animate-fade-up flex-col gap-1.5">
              {item.evidence.map((evidence, index) => (
                <blockquote
                  key={index}
                  className="rounded-r-lg border-l-2 border-accent bg-accent-soft/50 py-1.5 pl-3 pr-2"
                >
                  <span className="text-xs font-semibold uppercase tracking-wide text-accent-strong">
                    {evidence.section}
                  </span>
                  <span className="block whitespace-pre-wrap text-muted">{evidence.text}</span>
                </blockquote>
              ))}
            </div>
          </details>
        )}
      </div>
    </li>
  );
}
