import type { ApprovalFigures as Figures } from "../../api/types";
import { useApprovalFigures } from "../../approvals";
import { Card, Empty, Notice, Pending } from "../../components/ui";
import { count, duration, money, percent } from "../../format";
import { RangePicker, useRange } from "../../params";
import { MetricTile } from "../overview/MetricTile";

const REFUNDS: Record<string, { label: string; note: string }> = {
  demo: { label: "Refunded, simulated", note: "no money moved" },
  sandbox: { label: "Refunded, test system", note: "no real money moved" },
  production: { label: "Refunded", note: "confirmed by the provider" },
};

export function ApprovalFigures({ own }: { own: boolean }) {
  const [range] = useRange();
  const query = useApprovalFigures(range);
  return (
    <Card title={own ? "Results of your requests" : "Results of all requests"} action={<RangePicker />}>
      {query.data ? <Results figures={query.data} /> : <Pending query={query} />}
    </Card>
  );
}

function Results({ figures }: { figures: Figures }) {
  const { requested, approved, rejected, expired, refunds, unsettled } = figures;
  const decided = approved + rejected;
  return (
    <>
      {unsettled > 0 && (
        <div className="mb-4">
          <Notice tone="warning">
            {count(unsettled)} approved {unsettled === 1 ? "request has" : "requests have"} no clear result. Choose
            “All” above to find {unsettled === 1 ? "it" : "them"}. A manager must settle this.
          </Notice>
        </div>
      )}
      {requested === 0 ? (
        <Empty>No requests were made in this period.</Empty>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <MetricTile
            label="Requests"
            value={count(requested)}
            note={`${count(figures.requested_by_ai)} proposed by AI, ${count(expired)} expired undecided`}
          />
          <MetricTile
            label="Approved"
            value={percent(decided ? (100 * approved) / decided : null)}
            note={`${count(approved)} of ${count(decided)} decided`}
          />
          <MetricTile
            label="Typical time to decide"
            value={duration(figures.median_decision_minutes)}
            note="median, from request to decision"
          />
          {refunds.map(({ mode, currency, amount, count: n }) => (
            <MetricTile
              key={mode + currency}
              label={REFUNDS[mode]?.label ?? mode}
              value={money(amount, currency)}
              note={`${count(n)} ${n === 1 ? "refund" : "refunds"}, ${REFUNDS[mode]?.note ?? ""}`}
            />
          ))}
        </div>
      )}
    </>
  );
}
