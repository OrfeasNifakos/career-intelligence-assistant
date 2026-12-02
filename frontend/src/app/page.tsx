import { ApiStatus } from "@/components/api-status";
import { Workspace } from "@/components/workspace";

export default function Home() {
  return (
    <main className="mx-auto flex h-dvh w-full max-w-6xl flex-col gap-6 px-6 py-6">
      <header className="flex items-center justify-between gap-4">
        <h1 className="text-xl font-semibold tracking-tight">Career Intelligence Assistant</h1>
        <ApiStatus />
      </header>
      <Workspace />
    </main>
  );
}
