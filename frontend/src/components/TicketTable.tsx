import { Link } from "react-router";
import type { Ticket } from "../api/types";
import { shortDate, words } from "../format";
import { PriorityBadge, StatusBadge } from "./badges";
import { TableHead, TableScroll } from "./ui";

const AI: Record<string, string> = { none: "No", assisted: "Assisted", handled: "Handled" };

export function TicketTable({ tickets, withAssignee }: { tickets: Ticket[]; withAssignee?: boolean }) {
  const columns = ["Date", "Ticket", "Customer", "Issue", "Status", "Priority"];
  if (withAssignee) columns.push("Assigned to");
  return (
    <TableScroll label="Ticket list">
      <table className="w-full min-w-[44rem] text-left text-sm">
        <TableHead columns={[...columns, "AI involvement"]} />
        <tbody>
          {tickets.map((t) => (
            <tr key={t.id} className="border-line border-t">
              <td className="whitespace-nowrap py-2.5 pr-4 text-ink-2 tabular-nums">
                {shortDate(t.created_at)}
              </td>
              <td className="whitespace-nowrap pr-4 tabular-nums">
                <Link to={`/tickets/${t.id}`} className="text-accent-soft underline underline-offset-2 hover:text-ink">
                  {t.reference}
                </Link>
              </td>
              <td className="whitespace-nowrap pr-4">{t.customer.name}</td>
              <td className={`truncate pr-4 text-ink-2 ${withAssignee ? "max-w-72" : "max-w-44"}`} title={t.subject}>
                {t.subject}
              </td>
              <td className="pr-4">
                <StatusBadge status={t.status} />
              </td>
              <td className="pr-4">
                <PriorityBadge priority={t.priority} />
              </td>
              {withAssignee && (
                <td className="whitespace-nowrap pr-4 text-ink-2">{t.assignee?.full_name ?? "Nobody"}</td>
              )}
              <td className="text-ink-2">{AI[t.ai_involvement] ?? words(t.ai_involvement)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableScroll>
  );
}
