import { ApiStatus } from "@/components/api-status";
import { TargetIcon } from "@/components/icons";
import { Workspace } from "@/components/workspace";

export default function Home() {
  return (
    <main className="mx-auto flex h-dvh w-full max-w-7xl flex-col gap-5 px-4 py-5 sm:px-6">
      <header className="flex animate-fade-in items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <span className="grid h-10 w-10 place-items-center rounded-xl bg-accent text-xl text-white shadow-sm">
            <TargetIcon />
          </span>
          <div>
            <h1 className="text-lg font-semibold leading-tight tracking-tight">
              Career Intelligence Assistant
            </h1>
            <p className="text-sm text-muted">
              See how your resume fits each job, with the evidence quoted.
            </p>
          </div>
        </div>
        <ApiStatus />
      </header>
      <Workspace />
    </main>
  );
}
