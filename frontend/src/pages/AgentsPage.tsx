import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { AgentReport, AgentRow } from "../api/types";
import { Bars } from "../components/Bars";
import { Card, Empty, Pending, TableHead, TableScroll } from "../components/ui";
import { useDataset } from "../dataset";
import { count, duration, percent } from "../format";
import { RangePicker, useRange } from "../params";

export function AgentsPage() {
  const { dataset } = useDataset();
  const [range] = useRange();
  const query = useQuery({
    queryKey: ["agents", dataset, range],
    queryFn: () => api<AgentReport>("/analytics/agents", { query: { dataset, range } }),
  });
  return (
    <>
      <div className="mb-5">
        <RangePicker />
      </div>
      {query.data ? <Report report={query.data} /> : <Pending query={query} />}
    </>
  );
}

const COLUMNS = ["Tickets", "Resolved", "Resolution rate", "First reply", "Good ratings"];

function Results({ label, first, rows }: { label: string; first: string; rows: AgentRow[] }) {
  return (
    <TableScroll label={label}>
      <table className="w-full min-w-[38rem] text-left text-sm">
        <TableHead columns={[first, ...COLUMNS]} />
        <tbody className="tabular-nums">
          {rows.map((row, i) => (
            // Two people can have the same name.
            // oxlint-disable-next-line react/no-array-index-key
            <tr key={`${row.name}${i}`} className="border-line border-t">
              <th scope="row" className="py-2.5 pr-4 font-normal">
                {row.name}
              </th>
              <td>{count(row.handled)}</td>
              <td>{count(row.resolved)}</td>
              <td>{percent(row.resolution_rate)}</td>
              <td>{duration(row.first_reply_minutes)}</td>
              <td>{percent(row.satisfaction)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableScroll>
  );
}

function Report({ report }: { report: AgentReport }) {
  const { ai, team, agents, agent_names_visible: named } = report;
  if (ai.handled + team.handled === 0) {
    return (
      <Card title="Results">
        <Empty>No tickets were handled in this period.</Empty>
      </Card>
    );
  }
  return (
    <div className="space-y-5">
      <Card title="AI and agents compared">
        <Results label="AI and agents compared" first="Handled by" rows={[ai, team]} />
        <p className="mt-4 text-ink-3 text-xs">
          AI and agents get different kinds of tickets, so this is not a like-for-like test. All figures
          are for tickets opened in the period.
        </p>
      </Card>
      {named ? (
        agents.length > 0 && (
          <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_20rem]">
            <Card title="Results by agent">
              <Results label="Results by agent" first="Agent" rows={agents} />
            </Card>
            <Card title="Tickets resolved">
              <Bars
                rows={agents.map((a) => ({ label: a.name, value: a.resolved })).toSorted((a, b) => b.value - a.value)}
                color="var(--color-cyan)"
              />
            </Card>
          </div>
        )
      ) : (
        <p className="text-ink-3 text-sm">Only managers and admins can see results for each agent.</p>
      )}
    </div>
  );
}
