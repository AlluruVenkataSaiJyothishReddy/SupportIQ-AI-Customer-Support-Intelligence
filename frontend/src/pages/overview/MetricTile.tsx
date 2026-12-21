import { ArrowDownRight, ArrowRight, ArrowUpRight } from "lucide-react";

export function MetricTile({
  label,
  value,
  note,
  change,
}: {
  label: string;
  value: string;
  note: string;
  /** Leave out for figures with no comparison. */
  change?: { amount: number | null; text: string; higherIsBetter: boolean };
}) {
  const amount = change?.amount ?? null;
  const good = amount !== null && amount !== 0 && amount > 0 === change?.higherIsBetter;
  const Arrow = !amount ? ArrowRight : amount > 0 ? ArrowUpRight : ArrowDownRight;
  const tone = !amount ? "text-ink-2" : good ? "text-good" : "text-critical";
  return (
    <div className="rounded-2xl border border-line bg-card p-4">
      <p className="text-ink-2 text-sm">{label}</p>
      <p className="mt-1 font-semibold text-3xl tracking-tight">{value}</p>
      {change && (
        <p className={`mt-1 flex items-center gap-1 text-xs ${tone}`}>
          {amount === null ? (
            <span className="text-ink-3">Too little data to compare</span>
          ) : (
            <span className="flex items-center gap-1" title="Compared with the period of the same length before">
              <Arrow aria-hidden className="size-3.5" />
              {change.text} {amount === 0 ? "" : good ? "(better)" : "(worse)"}
            </span>
          )}
        </p>
      )}
      <p className="mt-1 text-ink-3 text-xs">{note}</p>
    </div>
  );
}
