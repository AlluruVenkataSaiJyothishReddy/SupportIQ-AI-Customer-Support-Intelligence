import { count } from "../format";

/** A number beside a link. Nothing is shown for zero. */
export function CountBadge({ value, meaning }: { value: number; meaning: string }) {
  if (!value) return null;
  return (
    // The spaces between the parts keep a screen reader from running the words together.
    <>
      {" "}
      <span
        title={`${count(value)} ${meaning}`}
        className="ml-auto rounded-full bg-warning/15 px-2 py-0.5 font-medium text-warning text-xs tabular-nums"
      >
        {count(value)} <span className="sr-only">{meaning}</span>
      </span>
    </>
  );
}
