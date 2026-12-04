import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";

import type { Source } from "@/lib/api";

const CITATION = /\[(S\d+(?:\s*,\s*S\d+)*)\]/g;
const CITATION_HREF = "#cite-";

/** Rewrite "[S1, S2]" into Markdown links so each reference renders as a chip. */
function linkCitations(text: string): string {
  return text.replace(CITATION, (_, refs: string) =>
    refs
      .split(",")
      .map((ref) => `[${ref.trim()}](${CITATION_HREF}${ref.trim()})`)
      .join(""),
  );
}

type Props = { id: string; content: string; sources: Source[] };

export function Answer({ id, content, sources }: Props) {
  const byRef = new Map(sources.map((source) => [source.ref, source]));
  const cited = sources.filter((source) => content.includes(source.ref));

  return (
    <div className="flex flex-col gap-3">
      <div className="answer">
        <Markdown
          remarkPlugins={[remarkGfm]}
          components={{
            a({ href, children }) {
              if (!href?.startsWith(CITATION_HREF)) {
                return (
                  <a href={href} target="_blank" rel="noopener noreferrer">
                    {children}
                  </a>
                );
              }
              const ref = href.slice(CITATION_HREF.length);
              const source = byRef.get(ref);
              // A reference the model made up has no source: show it as plain text.
              if (!source) return <span className="text-muted">[{ref}]</span>;
              return (
                <a
                  href={`#${id}-${ref}`}
                  title={`${source.document_title}: ${source.section}`}
                  className="citation"
                >
                  {ref}
                </a>
              );
            },
          }}
        >
          {linkCitations(content)}
        </Markdown>
      </div>

      {cited.length > 0 && (
        <details className="rounded-xl border border-line text-sm">
          <summary className="cursor-pointer px-3 py-2 text-muted transition hover:text-foreground">
            {cited.length} {cited.length === 1 ? "source" : "sources"}
          </summary>
          <ul className="flex flex-col divide-y divide-line border-t border-line">
            {cited.map((source) => (
              <li key={source.ref} id={`${id}-${source.ref}`} className="px-3 py-2 transition-colors target:bg-accent-soft">
                <p className="font-medium">
                  <span className="citation mr-2">{source.ref}</span>
                  {source.kind === "resume" ? "Resume" : "Job"}: {source.document_title}
                  <span className="text-muted"> · {source.section}</span>
                </p>
                <p className="mt-1 whitespace-pre-wrap text-muted">{source.text}</p>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
