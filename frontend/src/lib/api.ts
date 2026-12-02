/** Typed client for the backend API. All network calls go through this module. */

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Health = { status: string; environment: string };

export type DocumentKind = "resume" | "job";

export type DocumentSummary = {
  id: string;
  kind: DocumentKind;
  title: string;
  filename: string | null;
  chunk_count: number;
  created_at: string;
};

export type Source = {
  ref: string;
  document_id: string;
  document_title: string;
  kind: DocumentKind;
  section: string;
  text: string;
};

export type ChatTurn = { role: "user" | "assistant"; content: string };

export type ChatEvent =
  | { type: "text"; text: string }
  | { type: "tool"; name: string; detail: string }
  | { type: "sources"; sources: Source[] }
  | { type: "done"; rounds: number; input_tokens: number; output_tokens: number }
  | { type: "error"; message: string };

/** Turn a failed response into a readable message, using the API's `detail` when present. */
async function failure(response: Response): Promise<Error> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string") return new Error(body.detail);
  } catch {
    // Not JSON: fall through to the status text.
  }
  return new Error(`Request failed (${response.status})`);
}

export async function getHealth(signal?: AbortSignal): Promise<Health> {
  const response = await fetch(`${API_URL}/health`, { signal, cache: "no-store" });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as Health;
}

export async function listDocuments(signal?: AbortSignal): Promise<DocumentSummary[]> {
  const response = await fetch(`${API_URL}/documents`, { signal, cache: "no-store" });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as DocumentSummary[];
}

export async function uploadDocument(
  kind: DocumentKind,
  content: { file: File } | { text: string },
): Promise<void> {
  const form = new FormData();
  form.set("kind", kind);
  if ("file" in content) form.set("file", content.file);
  else form.set("text", content.text);
  const response = await fetch(`${API_URL}/documents`, { method: "POST", body: form });
  if (!response.ok) throw await failure(response);
}

export async function deleteDocument(id: string): Promise<void> {
  const response = await fetch(`${API_URL}/documents/${id}`, { method: "DELETE" });
  if (!response.ok) throw await failure(response);
}

/** Send a question and yield the server-sent events of the answer as they arrive. */
export async function* streamChat(
  message: string,
  history: ChatTurn[],
  signal?: AbortSignal,
): AsyncGenerator<ChatEvent> {
  const response = await fetch(`${API_URL}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, history }),
    signal,
  });
  if (!response.ok || !response.body) throw await failure(response);

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let boundary: number;
    while ((boundary = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const data = block.split("\n").find((line) => line.startsWith("data: "));
      if (data) yield JSON.parse(data.slice("data: ".length)) as ChatEvent;
    }
  }
}

export type FitStatus = "met" | "partial" | "missing";

export type RequirementFit = {
  requirement: {
    text: string;
    category: "skill" | "experience" | "education" | "other";
    priority: "must_have" | "nice_to_have";
  };
  status: FitStatus;
  rationale: string;
  evidence: { section: string; text: string }[];
};

export type FitReport = {
  job_id: string;
  job_title: string;
  resume_id: string;
  resume_title: string;
  score: number;
  summary: string;
  items: RequirementFit[];
};

/** Requirement-by-requirement fit of the latest resume against one job. Slow on first call. */
export async function getFitReport(jobId: string, signal?: AbortSignal): Promise<FitReport> {
  const response = await fetch(`${API_URL}/fit?job_id=${encodeURIComponent(jobId)}`, {
    signal,
    cache: "no-store",
  });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as FitReport;
}
