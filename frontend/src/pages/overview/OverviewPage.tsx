import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { FlaskConical } from "lucide-react";
import { useSearchParams } from "react-router";
import { api } from "../../api/client";
import type { Dataset, Overview, Range, TicketPage } from "../../api/types";
import { ConversationsChart } from "../../charts/ConversationsChart";
import { HealthGauge } from "../../charts/HealthGauge";
import { TopicsDonut } from "../../charts/TopicsDonut";
import { ChartCard } from "../../components/ChartCard";
import { Card, Empty, ErrorState, Segmented } from "../../components/ui";
import { bucketLabel, count, duration, percent, words } from "../../format";
import { MetricTile } from "./MetricTile";
import { Performance } from "./Performance";
import { RecentTickets } from "./RecentTickets";

const RANGES: { value: Range; label: string }[] = [
  { value: "30d", label: "30 days" },
  { value: "13w", label: "13 weeks" },
  { value: "6m", label: "6 months" },
  { value: "12m", label: "12 months" },
];
const DATASETS: { value: Dataset; label: string }[] = [
  { value: "live", label: "Live data" },
  { value: "demo", label: "Demo data" },
];

const points = (change: number | null) => `${Math.abs(Math.round(change ?? 0))} points`;

export function OverviewPage() {
  const [params, setParams] = useSearchParams();
  const range = RANGES.find((r) => r.value === params.get("range"))?.value ?? "6m";
  // Until someone chooses, the server decides: live data if there is any, otherwise demo.
  const chosen = DATASETS.find((d) => d.value === params.get("data"))?.value;
  const set = (key: string, value: string) =>
    setParams(
      (current) => {
        current.set(key, value);
        return current;
      },
      { replace: true },
    );

  const overview = useQuery({
    queryKey: ["overview", range, chosen],
    queryFn: () => api<Overview>("/analytics/overview", { query: { range, dataset: chosen } }),
    placeholderData: keepPreviousData,
  });
  const tickets = useQuery({
    queryKey: ["tickets", "recent", chosen],
    queryFn: () => api<TicketPage>("/tickets", { query: { limit: 10, dataset: chosen } }),
  });

  const data = overview.data;
  if (overview.isError) return <ErrorState error={overview.error} retry={() => overview.refetch()} />;
  if (!data) {
    return (
      <p role="status" className="py-24 text-center text-ink-3 text-sm">
        Loading the overview…
      </p>
    );
  }

  const { bucket } = data.period;
  const hasConversations = data.conversations.some((p) => p.ai + p.human > 0);
  const hasTopics = data.categories.some((c) => c.count > 0);
  const topicTotal = data.categories.reduce((sum, c) => sum + c.count, 0);

  return (
    <div className={overview.isPlaceholderData ? "opacity-60 transition-opacity" : ""}>
      <div className="mb-5 flex flex-wrap items-center gap-3">
        <Segmented label="Period" options={RANGES} value={range} onChange={(v) => set("range", v)} />
        <Segmented label="Data" options={DATASETS} value={data.dataset} onChange={(v) => set("data", v)} />
      </div>

      {data.dataset === "demo" && (
        <p className="mb-5 flex items-start gap-2.5 rounded-xl border border-warning/40 bg-warning/8 px-4 py-3 text-sm">
          <FlaskConical aria-hidden className="mt-0.5 size-4 shrink-0 text-warning" />
          <span>
            <strong className="font-semibold">Demo data.</strong> Every customer, agent and number on
            this page is invented. None of it measures real support or AI performance.
          </span>
        </p>
      )}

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
            ) : tickets.data ? (
              <RecentTickets tickets={tickets.data.items} />
            ) : (
              <Empty>Loading tickets…</Empty>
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
