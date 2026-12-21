import { useState } from "react";
import { Cell, Pie, PieChart } from "recharts";
import type { CategoryCount } from "../api/types";
import { count, percent, words } from "../format";

// Each topic keeps its colour whatever its size.
const COLORS: Record<string, string> = {
  billing: "var(--color-violet)",
  technical: "var(--color-cyan)",
  feature_request: "var(--color-rose)",
  account: "var(--color-amber)",
  other: "var(--color-other)",
};

export function TopicsDonut({ data }: { data: CategoryCount[] }) {
  const [active, setActive] = useState<string | null>(null);
  const total = data.reduce((sum, item) => sum + item.count, 0);
  const shown = data.find((item) => item.category === active);
  return (
    <div className="flex flex-1 flex-wrap items-center justify-center gap-x-5 gap-y-3">
      <div className="relative size-36 shrink-0">
        <PieChart width={144} height={144} accessibilityLayer={false}>
          <Pie
            data={data.filter((item) => item.count > 0)}
            dataKey="count"
            nameKey="category"
            innerRadius={48}
            outerRadius={70}
            startAngle={90}
            endAngle={-270}
            stroke="var(--color-card)"
            strokeWidth={2}
            isAnimationActive={false}
            onMouseEnter={(slice) => setActive(String(slice.name))}
            onMouseLeave={() => setActive(null)}
          >
            {data
              .filter((item) => item.count > 0)
              .map((item) => (
                <Cell
                  key={item.category}
                  fill={COLORS[item.category] ?? COLORS.other}
                  opacity={active && active !== item.category ? 0.35 : 1}
                />
              ))}
          </Pie>
        </PieChart>
        <div className="pointer-events-none absolute inset-0 grid place-content-center text-center">
          <span className="font-semibold text-xl">{count(shown?.count ?? total)}</span>
          <span className="text-[11px] text-ink-3">{shown ? "tickets" : "total"}</span>
        </div>
      </div>
      <ul className="min-w-36 flex-1 text-sm">
        {data.map((item) => (
          <li
            key={item.category}
            onMouseEnter={() => setActive(item.category)}
            onMouseLeave={() => setActive(null)}
            className="flex items-center gap-2 rounded px-1 py-1 hover:bg-raised"
          >
            <span
              aria-hidden
              className="size-2.5 rounded-sm"
              style={{ background: COLORS[item.category] ?? COLORS.other }}
            />
            <span className="flex-1 text-ink-2">{words(item.category)}</span>
            <span className="tabular-nums">{percent((100 * item.count) / total)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
