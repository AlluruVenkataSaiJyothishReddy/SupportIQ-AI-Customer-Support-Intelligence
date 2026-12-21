import { useQuery } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { type FormEvent, useState } from "react";
import { api } from "../../api/client";
import type { TicketPage } from "../../api/types";
import { useSession } from "../../auth/session";
import { PAGE_SIZE, Pager, usePage } from "../../components/Pager";
import { TicketTable } from "../../components/TicketTable";
import { Tabs } from "../../components/Tabs";
import { Card, Empty, Pending, Select, buttonStyle, fieldStyle, primaryStyle } from "../../components/ui";
import { keepWithin, useDataset } from "../../dataset";
import { useAddress } from "../../params";
import { NewTicket } from "./NewTicket";
import { CATEGORIES, PRIORITIES, STATUSES } from "./options";

export const TICKET_TABS = [
  { to: "/tickets", title: "Tickets" },
  { to: "/tickets/approvals", title: "Approvals" },
];
const any = (label: string) => ({ value: "", label });

export function TicketsPage() {
  const { user, can } = useSession();
  const { dataset } = useDataset();
  const [params, set] = useAddress();
  const page = usePage();
  const [creating, setCreating] = useState(false);
  const get = (key: string) => params.get(key) ?? "";
  const filter = (key: string) => (value: string) => set({ [key]: value, page: undefined });

  const status = get("status");
  const query = {
    dataset,
    search: get("search") || undefined,
    status: status && status !== "unresolved" ? status : undefined,
    unresolved: status === "unresolved" || undefined,
    priority: get("priority") || undefined,
    category: get("category") || undefined,
    assignee_id: get("mine") ? user?.id : undefined,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  };
  const tickets = useQuery({
    queryKey: ["tickets", dataset, query],
    queryFn: () => api<TicketPage>("/tickets", { query }),
    placeholderData: keepWithin(dataset),
  });
  const filtered = ["search", "status", "priority", "category", "mine"].some((key) => get(key));

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    filter("search")(String(new FormData(event.currentTarget).get("search")).trim());
  }

  return (
    <>
      <Tabs label="Tickets and approvals" tabs={TICKET_TABS} />
      <Card
        title="Tickets"
        action={
          can("tickets.write") && (
            <button type="button" onClick={() => setCreating(true)} className={primaryStyle}>
              <Plus aria-hidden className="size-4" /> New ticket
            </button>
          )
        }
      >
        <div className="mb-5 grid items-end gap-3 sm:grid-cols-2 lg:grid-cols-[minmax(0,1fr)_10rem_9rem_10rem_auto]">
          <form onSubmit={search} role="search" key={get("search")} className="flex items-end gap-2">
            <label className="min-w-0 flex-1 text-ink-2 text-sm">
              Search
              <input
                name="search"
                type="search"
                maxLength={100}
                defaultValue={get("search")}
                placeholder="Ticket, subject, customer or order"
                className={fieldStyle}
              />
            </label>
            <button type="submit" aria-label="Search" className={`${buttonStyle} min-h-10`}>
              <Search aria-hidden className="size-4" />
            </button>
          </form>
          <Select
            label="Status"
            value={status}
            onChange={filter("status")}
            options={[any("Any"), { value: "unresolved", label: "Not resolved" }, ...STATUSES]}
          />
          <Select label="Priority" value={get("priority")} onChange={filter("priority")} options={[any("Any"), ...PRIORITIES]} />
          <Select label="Category" value={get("category")} onChange={filter("category")} options={[any("Any"), ...CATEGORIES]} />
          <label className="flex min-h-10 items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={Boolean(get("mine"))}
              onChange={(event) => filter("mine")(event.target.checked ? "1" : "")}
              className="size-4 accent-accent"
            />
            Assigned to me
          </label>
        </div>
        {tickets.data ? (
          <div className={tickets.isPlaceholderData ? "opacity-60" : ""}>
            {tickets.data.total === 0 ? (
              <Empty>
                {filtered ? "No tickets match these filters." : dataset === "live" ? "No live tickets yet." : "No demo tickets."}
              </Empty>
            ) : (
              <>
                <TicketTable tickets={tickets.data.items} withAssignee />
                <Pager total={tickets.data.total} noun="tickets" />
              </>
            )}
          </div>
        ) : (
          <Pending query={tickets} />
        )}
      </Card>
      {creating && <NewTicket onClose={() => setCreating(false)} />}
    </>
  );
}
