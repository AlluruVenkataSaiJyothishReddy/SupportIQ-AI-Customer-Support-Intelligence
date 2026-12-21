import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { Bucket, ConversationPoint } from "../api/types";
import { bucketLabel, count } from "../format";

const SERIES = [
  { key: "ai", name: "Handled by AI", color: "var(--color-violet)" },
  { key: "human", name: "Handled by agents", color: "var(--color-cyan)" },
] as const;

const axisText = { fill: "var(--color-ink-3)", fontSize: 12 };

export function ConversationsChart({ data, bucket }: { data: ConversationPoint[]; bucket: Bucket }) {
  const last = data.at(-1)?.start;
  return (
    <div className="flex flex-1 flex-col">
      <ul className="mb-3 flex flex-wrap gap-x-5 gap-y-1 text-ink-2 text-xs">
        {SERIES.map((s) => (
          <li key={s.key} className="flex items-center gap-2">
            <span aria-hidden className="h-0.5 w-4 rounded" style={{ background: s.color }} />
            {s.name}
          </li>
        ))}
        <li className="text-ink-3">The latest {bucket} is still in progress</li>
      </ul>
      <div className="h-72 w-full">
        <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 600, height: 288 }}>
          <ComposedChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -12 }}>
            <defs>
              <linearGradient id="ai-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="var(--color-violet)" stopOpacity={0.3} />
                <stop offset="100%" stopColor="var(--color-violet)" stopOpacity={0} />
              </linearGradient>
            </defs>
            <CartesianGrid vertical={false} stroke="var(--color-line)" />
            <XAxis
              dataKey="start"
              tickFormatter={(start: string) => bucketLabel(start, bucket)}
              tick={axisText}
              axisLine={{ stroke: "var(--color-line)" }}
              tickLine={false}
              tickMargin={8}
              minTickGap={24}
            />
            <YAxis allowDecimals={false} tick={axisText} axisLine={false} tickLine={false} />
            <Tooltip
              cursor={{ stroke: "var(--color-ink-3)" }}
              isAnimationActive={false}
              content={({ active, payload }) => {
                const point = payload?.[0]?.payload as ConversationPoint | undefined;
                if (!active || !point) return null;
                return (
                  <div className="rounded-lg border border-line bg-raised px-3 py-2 text-xs shadow-lg">
                    <p className="mb-1 text-ink-2">
                      {bucketLabel(point.start, bucket, true)}
                      {point.start === last && " (so far)"}
                    </p>
                    {SERIES.map((s) => (
                      <p key={s.key} className="flex items-center gap-2">
                        <span aria-hidden className="h-0.5 w-3 rounded" style={{ background: s.color }} />
                        <strong className="font-semibold">{count(point[s.key])}</strong>
                        <span className="text-ink-2">{s.name}</span>
                      </p>
                    ))}
                  </div>
                );
              }}
            />
            <Line
              dataKey="human"
              stroke={SERIES[1].color}
              strokeWidth={2}
              dot={false}
              activeDot={{ r: 4, stroke: "var(--color-card)", strokeWidth: 2 }}
              isAnimationActive={false}
            />
            <Area
              dataKey="ai"
              stroke={SERIES[0].color}
              strokeWidth={2}
              fill="url(#ai-fill)"
              dot={false}
              activeDot={{ r: 5, stroke: "var(--color-ink)", strokeWidth: 2 }}
              isAnimationActive={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
