import { ChartLine, Table2 } from "lucide-react";
import { type ReactNode, useState } from "react";
import { Card } from "./ui";

/** A card whose chart can be swapped for a table of the same numbers. */
export function ChartCard({
  title,
  columns,
  rows,
  children,
  className,
}: {
  title: string;
  columns: string[];
  rows: (string | number)[][];
  children: ReactNode;
  className?: string;
}) {
  const [asTable, setAsTable] = useState(false);
  const Icon = asTable ? ChartLine : Table2;
  const label = `${title}: show as ${asTable ? "chart" : "table"}`;
  return (
    <Card
      title={title}
      className={className}
      action={
        <button
          type="button"
          aria-label={label}
          title={asTable ? "Show as chart" : "Show as table"}
          onClick={() => setAsTable(!asTable)}
          className="grid size-8 shrink-0 place-items-center rounded-lg text-ink-3 hover:bg-raised hover:text-ink"
        >
          <Icon aria-hidden className="size-4" />
        </button>
      }
    >
      {asTable ? (
        <div className="max-h-72 overflow-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-ink-3">
                {columns.map((column, i) => (
                  <th key={column} scope="col" className={`pb-2 font-medium ${i ? "text-right" : "text-left"}`}>
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {rows.map((row) => (
                <tr key={row[0]} className="border-line border-t">
                  {row.map((cell, i) => (
                    <td key={columns[i]} className={`py-1.5 ${i ? "text-right" : "text-ink-2"}`}>
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        children
      )}
    </Card>
  );
}
