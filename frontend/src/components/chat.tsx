"use client";

import { useEffect, useRef, useState } from "react";

import { Answer } from "@/components/answer";
import { streamChat, type ChatTurn, type Source } from "@/lib/api";

type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources: Source[];
  activity: string[];
  error: string | null;
};

const SUGGESTIONS = [
  "What skills am I missing for Job #1?",
  "How does my experience align with each job?",
  "Which job am I the strongest fit for, and why?",
  "What interview questions should I prepare for Job #1?",
];

const TOOL_LABELS: Record<string, string> = {
  search_documents: "Searching",
  get_document_profile: "Reading",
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
          const label = `${TOOL_LABELS[event.name] ?? event.name}: ${event.detail}`;
          update((message) => ({ ...message, activity: [...message.activity, label] }));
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
      <div className="flex-1 overflow-y-auto px-1" aria-live="polite">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col justify-center gap-4 py-10">
            <p className="text-lg text-zinc-600 dark:text-zinc-400">
              {ready
                ? "Ask how your resume fits a job. Answers cite the passages they rely on."
                : "Add a resume and at least one job posting to get started."}
            </p>
            <div className="flex flex-wrap gap-2">
              {SUGGESTIONS.map((suggestion) => (
                <button
                  key={suggestion}
                  type="button"
                  disabled={!ready}
                  onClick={() => ask(suggestion)}
                  className="rounded-full border border-black/10 px-3 py-1.5 text-sm hover:bg-black/5 disabled:opacity-50 dark:border-white/15 dark:hover:bg-white/10"
                >
                  {suggestion}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <ol className="flex flex-col gap-6 py-6">
            {messages.map((message) => (
              <li key={message.id} className={message.role === "user" ? "flex justify-end" : ""}>
                {message.role === "user" ? (
                  <p className="max-w-[80%] whitespace-pre-wrap rounded-2xl bg-emerald-600 px-4 py-2 text-white">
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
        className="flex gap-2 border-t border-black/10 pt-4 dark:border-white/15"
      >
        <input
          value={input}
          onChange={(event) => setInput(event.target.value)}
          maxLength={4000}
          disabled={!ready}
          placeholder={ready ? "Ask about fit, gaps or interview preparation" : "Add documents first"}
          aria-label="Your question"
          className="flex-1 rounded-xl border border-black/10 bg-transparent px-4 py-2.5 outline-none focus:border-emerald-600 disabled:opacity-50 dark:border-white/15"
        />
        <button
          type="submit"
          disabled={!ready || streaming || !input.trim()}
          className="rounded-xl bg-emerald-600 px-5 py-2.5 font-medium text-white hover:bg-emerald-700 disabled:opacity-50"
        >
          {streaming ? "Answering…" : "Ask"}
        </button>
      </form>
    </section>
  );
}

function AssistantMessage({ message, pending }: { message: Message; pending: boolean }) {
  return (
    <div className="flex flex-col gap-2">
      {message.activity.length > 0 && (
        <ul className="flex flex-col gap-0.5 text-xs text-zinc-500">
          {message.activity.map((step, index) => (
            <li key={index} className="truncate">
              {step}
            </li>
          ))}
        </ul>
      )}
      {message.content && <Answer id={message.id} content={message.content} sources={message.sources} />}
      {pending && !message.content && <p className="animate-pulse text-sm text-zinc-500">Thinking…</p>}
      {message.error && (
        <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">
          {message.error}
        </p>
      )}
    </div>
  );
}
