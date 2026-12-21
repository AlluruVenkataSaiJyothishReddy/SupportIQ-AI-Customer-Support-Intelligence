import type { Citation } from "../api/types";

/** The passages an AI text is based on, so a person can check it. */
export function Sources({ citations }: { citations: Citation[] }) {
  if (citations.length === 0) return null;
  return (
    <details className="mt-2 text-xs">
      <summary className="cursor-pointer text-accent-soft">
        {citations.length === 1 ? "1 source" : `${citations.length} sources`}
      </summary>
      <ul className="mt-2 space-y-2">
        {citations.map((c) => (
          <li key={c.number} className="border-line border-l-2 pl-3">
            <SourceName source={c} />
            <p className="mt-0.5 whitespace-pre-wrap break-words text-ink-2">{c.excerpt}</p>
          </li>
        ))}
      </ul>
    </details>
  );
}

export function SourceName({ source }: { source: Pick<Citation, "title" | "heading" | "page"> }) {
  return (
    <p className="font-medium">
      {source.title}
      {source.heading && source.heading !== source.title && ` › ${source.heading}`}
      {source.page !== null && `, page ${source.page}`}
    </p>
  );
}
