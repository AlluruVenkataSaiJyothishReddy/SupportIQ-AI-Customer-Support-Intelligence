import { useQuery } from "@tanstack/react-query";
import { api } from "../../api/client";
import type { Overview, TicketPage } from "../../api/types";
import { ConversationsChart } from "../../charts/ConversationsChart";
import { HealthGauge } from "../../charts/HealthGauge";
import { TopicsDonut } from "../../charts/TopicsDonut";
import { ChartCard } from "../../components/ChartCard";
import { TicketTable } from "../../components/TicketTable";
import { Card, Empty, ErrorState, Loading } from "../../components/ui";
import { keepWithin, useDataset } from "../../dataset";
import { bucketLabel, count, duration, percent, words } from "../../format";
import { RangePicker, useRange } from "../../params";
import { MetricTile } from "./MetricTile";
import { Performance } from "./Performance";

const points = (change: number | null) => `${Math.abs(Math.round(change ?? 0))} points`;

export function OverviewPage() {
  const [range] = useRange();
  const { dataset } = useDataset();
  const overview = useQuery({
    queryKey: ["overview", dataset, range],
    queryFn: () => api<Overview>("/analytics/overview", { query: { range, dataset } }),
    placeholderData: keepWithin(dataset),
  });
  const tickets = useQuery({
    queryKey: ["tickets", "recent", dataset],
    queryFn: () => api<TicketPage>("/tickets", { query: { limit: 10, dataset } }),
  });

  const data = overview.data;
  if (overview.isError) return <ErrorState error={overview.error} retry={() => overview.refetch()} />;
  if (!data) return <Loading>Loading the overview…</Loading>;

  const { bucket } = data.period;
  const hasConversations = data.conversations.some((p) => p.ai + p.human > 0);
  const hasTopics = data.categories.some((c) => c.count > 0);
  const topicTotal = data.categories.reduce((sum, c) => sum + c.count, 0);

  return (
    <div className={overview.isPlaceholderData ? "opacity-60 transition-opacity" : ""}>
      <div className="mb-5">
        <RangePicker />
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="flex min-w-0 flex-col gap-5">
          <section aria-label="Key metrics" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <MetricTile
              label="CSAT score"
              value={percent(data.satisfaction.value)}
              note={`4 or 5 out of 5, from ${count(data.satisfaction.sample)} ratings`}
              change={{
                amount: data.satisfaction.change,
                text: points(data.satisfaction.change),
                higherIsBetter: true,
              }}
            />
            <MetricTile
              label="AI resolution rate"
              value={percent(data.ai_resolution.value)}
              note={`of ${count(data.ai_resolution.sample)} resolved tickets`}
              change={{
                amount: data.ai_resolution.change,
                text: points(data.ai_resolution.change),
                higherIsBetter: true,
              }}
            />
            <MetricTile
              label="Avg. response time"
              value={duration(data.first_reply_minutes.value)}
              note={`to first reply, ${count(data.first_reply_minutes.sample)} tickets`}
              change={{
                amount: data.first_reply_minutes.change,
                text: duration(Math.abs(data.first_reply_minutes.change ?? 0)),
                higherIsBetter: false,
              }}
            />
            <MetricTile
              label="Open backlog"
              value={count(data.backlog)}
              note={`right now, ${count(data.backlog_high_priority)} high or urgent`}
            />
          </section>

          <ChartCard
            title="AI-managed conversations over time"
            columns={["Period", "AI", "Agents"]}
            rows={data.conversations.map((p) => [bucketLabel(p.start, bucket, true), p.ai, p.human])}
          >
            {hasConversations ? (
              <ConversationsChart data={data.conversations} bucket={bucket} />
            ) : (
              <Empty>No conversations in this period.</Empty>
            )}
          </ChartCard>

          <Card title="Recent customer tickets">
            {tickets.isError ? (
              <ErrorState error={tickets.error} retry={() => tickets.refetch()} />
            ) : !tickets.data ? (
              <Empty>Loading tickets…</Empty>
            ) : tickets.data.items.length === 0 ? (
              <Empty>No tickets yet.</Empty>
            ) : (
              <TicketTable tickets={tickets.data.items} />
            )}
          </Card>
        </div>

        <div className="grid content-start gap-5 md:grid-cols-2 xl:grid-cols-1">
          <Card title="Customer health score">
            <HealthGauge health={data.health} />
          </Card>
          <ChartCard
            title="Support topics by category"
            columns={["Topic", "Tickets", "Share"]}
            rows={data.categories.map((c) => [
              words(c.category),
              c.count,
              percent(topicTotal ? (100 * c.count) / topicTotal : null),
            ])}
          >
            {hasTopics ? <TopicsDonut data={data.categories} /> : <Empty>No tickets in this period.</Empty>}
          </ChartCard>
          <Performance data={data} />
        </div>
      </div>
    </div>
  );
}
