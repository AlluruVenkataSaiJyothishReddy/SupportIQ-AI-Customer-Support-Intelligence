import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api } from "../api/client";
import type { SentimentReport } from "../api/types";
import { MOODS, SentimentByTopic, SentimentOverTime, moodTotal } from "../charts/SentimentCharts";
import { Bars } from "../components/Bars";
import { ChartCard } from "../components/ChartCard";
import { Card, Empty, Pending, TableHead, TableScroll } from "../components/ui";
import { useDataset } from "../dataset";
import { bucketLabel, count, percent, words } from "../format";
import { RangePicker, useRange } from "../params";
import { MetricTile } from "./overview/MetricTile";

export function SentimentPage() {
  const { dataset } = useDataset();
  const [range] = useRange();
  const query = useQuery({
    queryKey: ["sentiment", dataset, range],
    queryFn: () => api<SentimentReport>("/analytics/sentiment", { query: { dataset, range } }),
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

function Report({ report }: { report: SentimentReport }) {
  const { assessed, not_assessed, points, categories, intents, risk_customers } = report;
  const share = (key: "positive" | "negative") =>
    percent(assessed ? (100 * points.reduce((sum, p) => sum + p[key], 0)) / assessed : null);
  const { bucket } = report.period;
  const empty = <Empty>No ticket in this period has been assessed.</Empty>;

  return (
    <div className="space-y-5">
      <section aria-label="Key metrics" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <MetricTile label="Positive tickets" value={share("positive")} note="of assessed tickets" />
        <MetricTile label="Negative tickets" value={share("negative")} note="of assessed tickets" />
        <MetricTile
          label="Assessed tickets"
          value={count(assessed)}
          note={not_assessed ? `${count(not_assessed)} more not assessed` : "every ticket in the period"}
        />
        <MetricTile
          label="Customers at risk"
          value={risk_customers.length === 10 ? "10+" : count(risk_customers.length)}
          note="right now, listed below"
        />
      </section>
      {not_assessed > 0 && (
        <p className="text-ink-2 text-sm">
          AI assesses a ticket when its customer uses the chatbot, or when an agent asks for a category
          suggestion. The others are left out of the percentages, not counted as neutral.
        </p>
      )}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <ChartCard
          title="Ticket sentiment over time"
          columns={["Period", ...MOODS.map((m) => m.name)]}
          rows={points.map((p) => [bucketLabel(p.start, bucket, true), p.positive, p.neutral, p.negative])}
        >
          {assessed ? <SentimentOverTime points={points} bucket={bucket} /> : empty}
        </ChartCard>
        <ChartCard
          title="Sentiment by topic"
          columns={["Topic", ...MOODS.map((m) => m.name)]}
          rows={categories.map((c) => [words(c.category), c.positive, c.neutral, c.negative])}
        >
          {categories.some(moodTotal) ? <SentimentByTopic categories={categories} /> : empty}
        </ChartCard>
        <Card title="Customers at risk">
          {risk_customers.length ? (
            <>
              <p className="-mt-3 mb-4 text-ink-3 text-xs">
                They have an open ticket that is negative, urgent or escalated. Most serious first.
              </p>
              <TableScroll label="Customers at risk">
                <table className="w-full min-w-[32rem] text-left text-sm">
                  <TableHead columns={["Customer", "Open", "Escalated", "Urgent", "Negative, ever"]} />
                  <tbody className="tabular-nums">
                    {risk_customers.map((c) => (
                      <tr key={c.id} className="border-line border-t">
                        <td className="py-2.5 pr-4">
                          <Link
                            to={`/tickets?search=${encodeURIComponent(c.name)}`}
                            className="text-accent-soft underline underline-offset-2"
                          >
                            {c.name}
                          </Link>
                          {c.company && <span className="text-ink-3"> {c.company}</span>}
                        </td>
                        <td>{c.open_tickets}</td>
                        <td>{c.escalated_open}</td>
                        <td>{c.urgent_open}</td>
                        <td>{c.negative_tickets}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableScroll>
            </>
          ) : (
            <Empty>No customer has an open ticket at risk.</Empty>
          )}
        </Card>
        <Card title="What customers ask about">
          {intents.length ? (
            <>
              <p className="-mt-3 mb-4 text-ink-3 text-xs">Customer messages by detected intent</p>
              <Bars
                rows={intents.map((i) => ({ label: words(i.category), value: i.count }))}
                color="var(--color-violet)"
              />
            </>
          ) : (
            <Empty>No message in this period has an intent.</Empty>
          )}
        </Card>
      </div>
    </div>
  );
}
