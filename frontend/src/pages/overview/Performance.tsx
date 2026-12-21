import type { AgentRow, Overview } from "../../api/types";
import { Card, Empty } from "../../components/ui";
import { count, duration, percent } from "../../format";

function Row({ row, color }: { row: AgentRow; color: string }) {
  const rate = row.resolution_rate;
  return (
    <li>
      <div className="mb-1 flex justify-between gap-2 text-sm">
        <span className="truncate">{row.name}</span>
        <span className="tabular-nums">{percent(rate)}</span>
      </div>
      <div aria-hidden className="h-1.5 overflow-hidden rounded-full bg-raised">
        <div className="h-full rounded-full" style={{ width: `${rate ?? 0}%`, background: color }} />
      </div>
      <p className="mt-1 text-ink-3 text-xs">
        {count(row.handled)} tickets · {duration(row.first_reply_minutes)} first reply ·{" "}
        {percent(row.satisfaction)} good ratings
      </p>
    </li>
  );
}

export function Performance({ data }: { data: Overview }) {
  const people = data.agent_names_visible ? [data.team, ...data.agents] : [data.team];
  return (
    <Card title="Agent vs. AI performance">
      {data.ai.handled + data.team.handled === 0 ? (
        <Empty>No tickets were handled in this period.</Empty>
      ) : (
        <>
          <p className="-mt-3 mb-3 text-ink-3 text-xs">Share of their tickets that are resolved</p>
          <ul className="space-y-3">
            <Row row={data.ai} color="var(--color-violet)" />
            {people.map((row, i) => (
              <Row key={`${i}-${row.name}`} row={row} color="var(--color-cyan)" />
            ))}
          </ul>
          <p className="mt-3 text-ink-3 text-xs">
            AI and agents get different kinds of tickets, so this is not a like-for-like test.
          </p>
        </>
      )}
    </Card>
  );
}
