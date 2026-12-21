import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Bucket, Moods, SentimentReport } from "../api/types";
import { bucketLabel, count, percent, words } from "../format";

export const MOODS = [
  { key: "positive", name: "Positive", color: "var(--color-cyan)" },
  { key: "neutral", name: "Neutral", color: "var(--color-neutral)" },
  { key: "negative", name: "Negative", color: "var(--color-rose)" },
] as const;

const axisText = { fill: "var(--color-ink-3)", fontSize: 12 };
export const moodTotal = (m: Moods) => m.positive + m.neutral + m.negative;

export function MoodLegend() {
  return (
    <ul className="mb-3 flex flex-wrap gap-x-5 gap-y-1 text-ink-2 text-xs">
      {MOODS.map((m) => (
        <li key={m.key} className="flex items-center gap-2">
          <span aria-hidden className="size-2.5 rounded-sm" style={{ background: m.color }} />
          {m.name}
        </li>
      ))}
    </ul>
  );
}

export function SentimentOverTime({ points, bucket }: { points: SentimentReport["points"]; bucket: Bucket }) {
  return (
    <>
      <MoodLegend />
      <div className="h-72 w-full">
        <ResponsiveContainer width="100%" height="100%" initialDimension={{ width: 600, height: 288 }}>
          <BarChart data={points} margin={{ top: 8, right: 12, bottom: 0, left: -12 }} maxBarSize={36}>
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
              cursor={{ fill: "var(--color-raised)" }}
              isAnimationActive={false}
              content={({ active, payload }) => {
                const point = payload?.[0]?.payload as SentimentReport["points"][number] | undefined;
                if (!active || !point) return null;
                return (
                  <div className="rounded-lg border border-line bg-raised px-3 py-2 text-xs shadow-lg">
                    <p className="mb-1 text-ink-2">{bucketLabel(point.start, bucket, true)}</p>
                    {MOODS.map((m) => (
                      <p key={m.key} className="flex items-center gap-2">
                        <span aria-hidden className="size-2.5 rounded-sm" style={{ background: m.color }} />
                        <strong className="font-semibold">{count(point[m.key])}</strong>
                        <span className="text-ink-2">{m.name}</span>
                      </p>
                    ))}
                  </div>
                );
              }}
            />
            {MOODS.map((m) => (
              <Bar
                key={m.key}
                dataKey={m.key}
                stackId="mood"
                fill={m.color}
                stroke="var(--color-card)"
                strokeWidth={1}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
    </>
  );
}

/** One full-width bar per topic, split by mood. The share of negative tickets is written out. */
export function SentimentByTopic({ categories }: { categories: SentimentReport["categories"] }) {
  return (
    <>
      <MoodLegend />
      <ul className="space-y-4">
        {categories.map((c) => {
          const total = moodTotal(c);
          return (
            <li key={c.category} className="text-sm">
              <div className="mb-1.5 flex justify-between gap-2">
                <span>{words(c.category)}</span>
                <span className="text-ink-2">
                  {total ? `${percent((100 * c.negative) / total)} negative` : "No tickets"}
                </span>
              </div>
              <div className="flex h-2.5 gap-0.5 overflow-hidden rounded-full bg-raised">
                {MOODS.map(
                  (m) =>
                    c[m.key] > 0 && (
                      <div
                        key={m.key}
                        title={`${m.name}: ${count(c[m.key])}`}
                        style={{ flexGrow: c[m.key], background: m.color }}
                      />
                    ),
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </>
  );
}
