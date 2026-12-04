"use client";

import { useEffect, useRef, useState } from "react";

import { Answer } from "@/components/answer";
import { FileIcon, SearchIcon, SendIcon, SparkIcon } from "@/components/icons";
import { streamChat, type ChatTurn, type Source } from "@/lib/api";

type Step = { tool: string; detail: string };

type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources: Source[];
  activity: Step[];
  error: string | null;
};

const SUGGESTIONS = [
  "What skills am I missing for Job #1?",
  "How does my experience align with each job?",
  "Which job am I the strongest fit for, and why?",
  "What interview questions should I prepare for Job #1?",
];

const TOOLS: Record<string, { label: string; icon: React.ReactNode }> = {
  search_documents: { label: "Searched", icon: <SearchIcon /> },
  get_document_profile: { label: "Read", icon: <FileIcon /> },
  get_fit_report: { label: "Checked fit", icon: <SparkIcon /> },
};

function newMessage(role: Message["role"], content = ""): Message {
  return { id: crypto.randomUUID(), role, content, sources: [], activity: [], error: null };
}

export function Chat({ ready }: { ready: boolean }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => () => controller.current?.abort(), []);
  useEffect(() => {
    // Braces matter: scrollIntoView may return a promise, and an effect must not return one.
    end.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  async function ask(question: string) {
    const text = question.trim();
    if (!text || streaming) return;

    // Only the visible text of earlier turns is sent; failed turns are left out.
    const history: ChatTurn[] = messages
      .filter((message) => message.content && !message.error)
      .map(({ role, content }) => ({ role, content }));
    const answer = newMessage("assistant");
    setMessages((current) => [...current, newMessage("user", text), answer]);
    setInput("");
    setStreaming(true);

    const update = (change: (message: Message) => Message) =>
      setMessages((current) => current.map((message) => (message.id === answer.id ? change(message) : message)));

    controller.current = new AbortController();
    try {
      for await (const event of streamChat(text, history, controller.current.signal)) {
        if (event.type === "text") {
          update((message) => ({ ...message, content: message.content + event.text }));
        } else if (event.type === "tool") {
          const step = { tool: event.name, detail: event.detail };
          update((message) => ({ ...message, activity: [...message.activity, step] }));
        } else if (event.type === "sources") {
          update((message) => ({ ...message, sources: [...message.sources, ...event.sources] }));
        } else if (event.type === "error") {
          update((message) => ({ ...message, error: event.message }));
        }
      }
    } catch (cause) {
      if (!controller.current.signal.aborted) {
        const reason = cause instanceof Error ? cause.message : "The request failed.";
        update((message) => ({ ...message, error: reason }));
      }
    } finally {
      setStreaming(false);
    }
  }

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <div className="scroll-area flex-1 overflow-y-auto pr-1" aria-live="polite">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-5 py-10 text-center">
            <span className="grid h-14 w-14 animate-pop place-items-center rounded-2xl bg-accent-soft text-3xl text-accent-strong">
              <SparkIcon />
            </span>
            <div>
              <h2 className="text-xl font-semibold tracking-tight">Ask about your fit</h2>
              <p className="mt-1 text-muted">
                {ready
                  ? "Answers cite the passages they rely on."
                  : "Add a resume and at least one job posting to get started."}
              </p>
            </div>
            <div className="grid w-full max-w-2xl gap-2 sm:grid-cols-2">
              {SUGGESTIONS.map((suggestion, index) => (
                <button
                  key={suggestion}
                  type="button"
                  disabled={!ready}
                  onClick={() => ask(suggestion)}
                  className="animate-fade-up rounded-xl border border-line px-4 py-3 text-left text-sm transition hover:-translate-y-0.5 hover:border-accent/50 hover:shadow-sm active:translate-y-0 disabled:pointer-events-none disabled:opacity-50"
                  style={{ animationDelay: `${100 + index * 70}ms` }}
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <ol className="flex flex-col gap-6 py-4">
            {messages.map((message) => (
              <li
                key={message.id}
                className={`animate-fade-up ${message.role === "user" ? "flex justify-end" : ""}`}
              >
                {message.role === "user" ? (
                  <p className="max-w-[80%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-accent px-4 py-2.5 text-white shadow-sm">
                    {message.content}
                  </p>
                ) : (
                  <AssistantMessage message={message} pending={streaming && message === messages.at(-1)} />
                )}
              </li>
            ))}
          </ol>
        )}
        <div ref={end} />
      </div>

      <form
        onSubmit={(event) => {
          event.preventDefault();
          void ask(input);
        }}
        className="mt-3 flex items-center gap-2 rounded-2xl border border-line bg-surface-muted/60 p-1.5 transition focus-within:border-accent focus-within:bg-surface focus-within:shadow-sm"
      >
        <input
          value={input}
          onChange={(event) => setInput(event.target.value)}
          maxLength={4000}
          disabled={!ready}
          placeholder={ready ? "Ask about fit, gaps or interview preparation" : "Add documents first"}
          aria-label="Your question"
          className="min-w-0 flex-1 bg-transparent px-3 py-2 outline-none placeholder:text-muted disabled:opacity-50"
        />
        <button
          type="submit"
          disabled={!ready || streaming || !input.trim()}
          aria-label="Send question"
          className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-accent text-lg text-white transition hover:bg-accent-strong active:scale-95 disabled:opacity-40"
        >
          <SendIcon />
        </button>
      </form>
    </section>
  );
}

function AssistantMessage({ message, pending }: { message: Message; pending: boolean }) {
  return (
    <div className="flex gap-3">
      <span className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-accent-soft text-base text-accent-strong">
        <SparkIcon />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-2.5">
        {message.activity.length > 0 && (
          <ul className="flex flex-wrap gap-1.5">
            {message.activity.map((step, index) => {
              const tool = TOOLS[step.tool] ?? { label: step.tool, icon: <SearchIcon /> };
              return (
                <li
                  key={index}
                  className="inline-flex max-w-full animate-pop items-center gap-1.5 rounded-full border border-line bg-surface-muted/60 px-2.5 py-1 text-xs text-muted"
                >
                  {tool.icon}
                  <span className="truncate">
                    {tool.label}: {step.detail}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
        {message.content && (
          <div>
            <Answer id={message.id} content={message.content} sources={message.sources} />
            {pending && (
              <span className="ml-0.5 inline-block h-4 w-0.5 animate-caret bg-accent align-middle" aria-hidden />
            )}
          </div>
        )}
        {pending && !message.content && (
          <span role="status" aria-label="Thinking" className="flex h-8 items-center gap-1">
            {[0, 1, 2].map((dot) => (
              <span
                key={dot}
                className="h-2 w-2 animate-dot rounded-full bg-accent"
                style={{ animationDelay: `${dot * 150}ms` }}
              />
            ))}
          </span>
        )}
        {message.error && (
          <p
            role="alert"
            className="animate-pop rounded-xl bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950 dark:text-red-300"
          >
            {message.error}
          </p>
        )}
      </div>
    </div>
  );
}
