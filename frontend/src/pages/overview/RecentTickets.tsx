import type { Ticket } from "../../api/types";
import { Badge, Empty, type Tone } from "../../components/ui";
import { shortDate, words } from "../../format";

const STATUS: Record<string, Tone> = {
  open: "info",
  in_progress: "info",
  waiting_on_customer: "warning",
  escalated: "critical",
  resolved: "good",
};
const PRIORITY: Record<string, Tone> = {
  low: "neutral",
  medium: "neutral",
  high: "warning",
  urgent: "critical",
};
const AI: Record<string, string> = { none: "No", assisted: "Assisted", handled: "Handled" };

export function RecentTickets({ tickets }: { tickets: Ticket[] }) {
  if (tickets.length === 0) return <Empty>No tickets yet.</Empty>;
  return (
    // Focusable so keyboard users can scroll it sideways on small screens.
    // oxlint-disable-next-line jsx-a11y/no-noninteractive-tabindex
    <div className="-mx-5 overflow-x-auto px-5" tabIndex={0} role="region" aria-label="Ticket list">
      <table className="w-full min-w-[44rem] text-left text-sm">
        <thead>
          <tr className="text-ink-3">
            {["Date", "Ticket", "Customer", "Issue", "Status", "Priority", "AI involvement"].map((h) => (
              <th key={h} scope="col" className="whitespace-nowrap pr-4 pb-2 font-medium last:pr-0">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {tickets.map((t) => (
            <tr key={t.id} className="border-line border-t">
              <td className="whitespace-nowrap py-2.5 pr-4 text-ink-2 tabular-nums">
                {shortDate(t.created_at)}
              </td>
              <td className="whitespace-nowrap pr-4 tabular-nums">{t.reference}</td>
              <td className="whitespace-nowrap pr-4">{t.customer.name}</td>
              <td className="max-w-44 truncate pr-4 text-ink-2" title={t.subject}>
                {t.subject}
              </td>
              <td className="pr-4">
                <Badge tone={STATUS[t.status] ?? "neutral"}>{t.status === "waiting_on_customer" ? "Waiting" : words(t.status)}</Badge>
              </td>
              <td className="pr-4">
                <Badge tone={PRIORITY[t.priority] ?? "neutral"}>{words(t.priority)}</Badge>
              </td>
              <td className="text-ink-2">{AI[t.ai_involvement] ?? t.ai_involvement}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
