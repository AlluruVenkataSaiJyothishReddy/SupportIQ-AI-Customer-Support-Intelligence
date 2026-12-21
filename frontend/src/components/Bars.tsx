import { count } from "../format";

/** Horizontal bars for comparing one number between things. */
export function Bars({ rows, color }: { rows: { label: string; value: number }[]; color: string }) {
  const max = Math.max(...rows.map((r) => r.value), 1);
  return (
    <ul className="space-y-3">
      {rows.map((row) => (
        <li key={row.label} className="text-sm">
          <div className="mb-1 flex justify-between gap-2">
            <span className="truncate">{row.label}</span>
            <span className="tabular-nums">{count(row.value)}</span>
          </div>
          <div aria-hidden className="h-1.5 rounded-full bg-raised">
            <div className="h-full rounded-full" style={{ width: `${(100 * row.value) / max}%`, background: color }} />
          </div>
        </li>
      ))}
    </ul>
  );
}
