import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, FlaskConical, Sparkles } from "lucide-react";
import { type FormEvent, useState } from "react";
import { Link, useParams } from "react-router";
import { NO_KEY, useAIReady } from "../../ai";
import { api } from "../../api/client";
import type { Draft, Person, Suggestion, TicketDetail, TicketEvent } from "../../api/types";
import { useSession } from "../../auth/session";
import { useChange } from "../../change";
import { Messages } from "../../components/Messages";
import { Sources } from "../../components/Sources";
import { PriorityBadge, SentimentBadge, StatusBadge } from "../../components/badges";
import { Badge, Card, DialogForm, Pending, Select, buttonStyle, fieldStyle, primaryStyle } from "../../components/ui";
import { dateTime, words } from "../../format";
import { chatClosed } from "../chat/ChatPanel";
import { OrderCard } from "./OrderCard";
import { CATEGORIES, PRIORITIES, STATUSES } from "./options";

export function TicketPage() {
  const { id = "" } = useParams();
  const ticket = useQuery({
    queryKey: ["ticket", id],
    queryFn: () => api<TicketDetail>(`/tickets/${encodeURIComponent(id)}`),
  });
  return (
    <>
      <Link to="/tickets" className="mb-4 inline-flex items-center gap-2 text-ink-2 text-sm hover:text-ink">
        <ArrowLeft aria-hidden className="size-4" /> All tickets
      </Link>
      {ticket.data ? <Detail key={id} ticket={ticket.data} /> : <Pending query={ticket} />}
    </>
  );
}

function Detail({ ticket }: { ticket: TicketDetail }) {
  const { can } = useSession();
  return (
    <>
      <div className="mb-5">
        <p className="flex flex-wrap items-center gap-2 text-ink-2 text-sm">
          <span className="tabular-nums">{ticket.reference}</span>
          <StatusBadge status={ticket.status} />
          <PriorityBadge priority={ticket.priority} />
          {ticket.is_demo && (
            <Badge tone="warning">
              <FlaskConical aria-hidden className="mr-1 size-4" /> Demo ticket: invented
            </Badge>
          )}
        </p>
        <h2 className="mt-2 break-words font-semibold text-xl">{ticket.subject}</h2>
        <p className="mt-1 text-ink-2 text-sm">
          {ticket.customer.name}
          {ticket.customer.company && `, ${ticket.customer.company}`} · {ticket.customer_email} · opened{" "}
          {dateTime(ticket.created_at)} via {ticket.channel}
        </p>
      </div>
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex min-w-0 flex-col gap-5">
          {ticket.description && (
            <Card title="What happened">
              <p className="whitespace-pre-wrap break-words text-ink-2 text-sm">{ticket.description}</p>
            </Card>
          )}
          <Card title="Conversation">
            <Messages messages={ticket.messages} />
            {can("ai.use") && !chatClosed(ticket) && (
              <Link to={`/chat?ticket=${ticket.id}`} className="mt-4 text-accent-soft text-sm underline underline-offset-2">
                Continue in the chatbot
              </Link>
            )}
            <Reply ticket={ticket} />
          </Card>
          <OrderCard ticket={ticket} />
        </div>
        <div className="grid content-start gap-5 md:grid-cols-2 xl:grid-cols-1">
          <Manage ticket={ticket} />
          <Card title="History">
            <ol className="space-y-3 text-sm">
              {ticket.events.toReversed().map((event) => (
                <li key={`${event.occurred_at}${event.event}`} className="border-line border-l-2 pl-3">
                  <p className="break-words">{describe(event)}</p>
                  <p className="text-ink-3 text-xs">
                    {event.actor} · {dateTime(event.occurred_at)}
                  </p>
                </li>
              ))}
            </ol>
            {ticket.events.length === 0 && <p className="text-ink-3 text-sm">Nothing recorded yet.</p>}
          </Card>
        </div>
      </div>
    </>
  );
}

function describe({ event, detail }: TicketEvent): string {
  const { from, to, reason } = detail;
  if (event === "assigned") return to ? `Assigned to ${to}` : "Assignment removed";
  if (event === "replied") return "Reply recorded";
  if (event === "ai_drafted") return "Suggested a reply";
  if (event === "ai_classified") {
    return `Suggested ${words(detail.category ?? "").toLowerCase()}, ${detail.priority} priority: ${reason}`;
  }
  if (event === "first_response") return "First reply";
  if (event === "escalated" && reason) return `Escalated: ${reason}`;
  if (event.endsWith("_changed") && from && to) {
    return `${words(event.replace("_changed", ""))} changed from ${words(from).toLowerCase()} to ${words(to).toLowerCase()}`;
  }
  return words(event);
}

function Reply({ ticket }: { ticket: TicketDetail }) {
  const { can } = useSession();
  const reply = useChange((body: string) =>
    api(`/tickets/${ticket.id}/replies`, { method: "POST", body: { body } }),
  );
  const ready = useAIReady();
  const [text, setText] = useState("");
  const suggest = useChange(() => api<Draft>(`/tickets/${ticket.id}/draft`, { method: "POST" }));
  if (!can("tickets.write")) return null;
  if (ticket.status === "resolved") {
    return <p className="mt-5 text-ink-3 text-sm">Reopen the ticket to add a reply.</p>;
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    reply.mutate(text, {
      onSuccess: () => {
        setText("");
        suggest.reset();
      },
    });
  }

  return (
    <form onSubmit={submit} className="mt-5 border-line border-t pt-4">
      <label className="block text-ink-2 text-sm">
        Add a reply
        <textarea
          value={text}
          onChange={(event) => setText(event.target.value)}
          required
          minLength={2}
          maxLength={8000}
          rows={4}
          className={`${fieldStyle} py-2`}
        />
      </label>
      {can("ai.use") && (
        <div className="mt-3 text-sm">
          <button
            type="button"
            disabled={!ready || suggest.isPending || text.trim() !== ""}
            title={ready === false ? NO_KEY : text.trim() ? "Clear your reply first" : undefined}
            onClick={() =>
              suggest.mutate(undefined, {
                // Never replace what someone typed while waiting.
                onSuccess: (draft) => setText((typed) => typed || (draft.text ?? "")),
              })
            }
            className={buttonStyle}
          >
            <Sparkles aria-hidden className="size-4" /> {suggest.isPending ? "Writing…" : "Suggest a reply"}
          </button>
          {ready === false && <p className="mt-2 text-ink-3 text-xs">{NO_KEY}</p>}
          {suggest.error && (
            <p role="alert" className="mt-2 text-critical">
              {suggest.error.message}
            </p>
          )}
          {suggest.data &&
            (suggest.data.text === null ? (
              <p role="status" className="mt-2 text-ink-2">
                The knowledge base has no answer to this, so nothing was suggested.
              </p>
            ) : (
              <div role="status" className="mt-2 text-ink-2">
                Written by AI. Check it against its sources before saving.
                <Sources citations={suggest.data.citations} />
              </div>
            ))}
        </div>
      )}
      {reply.error && (
        <p role="alert" className="mt-2 text-critical text-sm">
          {reply.error.message}
        </p>
      )}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
        <p className="max-w-md text-ink-3 text-xs">
          Saved here only. SupportIQ has no email or chat connection yet, so the customer does not receive it.
        </p>
        <button type="submit" disabled={reply.isPending} className={primaryStyle}>
          {reply.isPending ? "Saving…" : "Save reply"}
        </button>
      </div>
    </form>
  );
}

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3">
      <dt className="text-ink-2">{label}</dt>
      <dd className="text-right">{children}</dd>
    </div>
  );
}

function Manage({ ticket }: { ticket: TicketDetail }) {
  const { can } = useSession();
  const [escalating, setEscalating] = useState(false);
  const update = useChange((body: object) => api(`/tickets/${ticket.id}`, { method: "PATCH", body }));
  const escalate = useChange((reason: string) =>
    api(`/tickets/${ticket.id}/escalate`, { method: "POST", body: { reason } }),
  );
  const canWrite = can("tickets.write");
  const locked = !canWrite || update.isPending;
  const change = (field: string) => (value: string) => update.mutate({ [field]: value });
  const canEscalate = canWrite && !["escalated", "resolved"].includes(ticket.status);

  return (
    <Card title="Details">
      <div className="space-y-4">
        <Select
          label="Status"
          value={ticket.status}
          disabled={locked}
          onChange={change("status")}
          // Escalating needs a reason, so it has its own button.
          options={STATUSES.map((s) => ({ ...s, disabled: s.value === "escalated" }))}
        />
        <Select label="Priority" value={ticket.priority} disabled={locked} onChange={change("priority")} options={PRIORITIES} />
        <Select label="Category" value={ticket.category} disabled={locked} onChange={change("category")} options={CATEGORIES} />
        {canWrite && can("ai.use") && <Classify ticket={ticket} />}
        <Assignee ticket={ticket} disabled={locked} assign={(id) => update.mutate({ assignee_id: id })} />
        {update.error && (
          <p role="alert" className="text-critical text-sm">
            {update.error.message}
          </p>
        )}
        <dl className="space-y-2 border-line border-t pt-4 text-sm">
          <Fact label="Sentiment">
            <SentimentBadge sentiment={ticket.sentiment} />
          </Fact>
          <Fact label="First reply">{ticket.first_response_at ? dateTime(ticket.first_response_at) : "Not yet"}</Fact>
          {ticket.resolved_at && (
            <Fact label="Resolved">
              {dateTime(ticket.resolved_at)} by {ticket.resolved_by === "ai" ? "AI" : "an agent"}
            </Fact>
          )}
          {ticket.csat_score !== null && <Fact label="Customer rating">{ticket.csat_score} of 5</Fact>}
        </dl>
        {canEscalate && (
          <button type="button" onClick={() => setEscalating(true)} className={`${buttonStyle} w-full`}>
            Escalate
          </button>
        )}
      </div>
      {escalating && (
        <DialogForm
          title={`Escalate ${ticket.reference}`}
          action="Escalate"
          onClose={() => setEscalating(false)}
          onSubmit={(form) => escalate.mutateAsync(String(form.get("reason")))}
        >
          <label className="block text-ink-2 text-sm">
            Why does this need someone more senior?
            <textarea name="reason" required minLength={5} maxLength={500} rows={3} className={`${fieldStyle} py-2`} />
          </label>
        </DialogForm>
      )}
    </Card>
  );
}

/** AI suggests a category and priority; a person decides whether to use them. */
function Classify({ ticket }: { ticket: TicketDetail }) {
  const ready = useAIReady();
  const classify = useChange(() => api<Suggestion>(`/tickets/${ticket.id}/classification`, { method: "POST" }));
  const apply = useChange(({ category, priority }: Suggestion) =>
    api(`/tickets/${ticket.id}`, { method: "PATCH", body: { category, priority } }),
  );
  const { data } = classify;
  const same = data?.category === ticket.category && data.priority === ticket.priority;
  const error = classify.error ?? apply.error;
  return (
    <div className="text-sm">
      <button
        type="button"
        disabled={!ready || classify.isPending}
        title={ready === false ? NO_KEY : undefined}
        onClick={() => classify.mutate(undefined)}
        className={`${buttonStyle} w-full`}
      >
        <Sparkles aria-hidden className="size-4" />{" "}
        {classify.isPending ? "Reading the ticket…" : "Suggest category and priority"}
      </button>
      {error && (
        <p role="alert" className="mt-2 text-critical">
          {error.message}
        </p>
      )}
      {data && (
        <div role="status" className="mt-3 rounded-xl border border-line bg-raised/50 p-3">
          <p>
            AI suggests <strong className="font-semibold">{words(data.category)}</strong>,{" "}
            <strong className="font-semibold">{data.priority}</strong> priority.
          </p>
          <p className="mt-1 break-words text-ink-2">{data.reason}</p>
          {same ? (
            <p className="mt-2 text-ink-3 text-xs">The ticket already has these.</p>
          ) : (
            <button type="button" disabled={apply.isPending} onClick={() => apply.mutate(data)} className={`${buttonStyle} mt-3`}>
              Use these
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function Assignee({
  ticket,
  disabled,
  assign,
}: {
  ticket: TicketDetail;
  disabled: boolean;
  assign: (id: string | null) => void;
}) {
  const { user, can } = useSession();
  const canAssign = can("tickets.assign");
  const dataset = ticket.is_demo ? "demo" : "live";
  const people = useQuery({
    queryKey: ["assignable-users", dataset],
    queryFn: () => api<Person[]>("/assignable-users", { query: { dataset } }),
    enabled: canAssign,
  });
  const { assignee } = ticket;

  if (canAssign) {
    // The current assignee may have left, and the signed-in manager may always take a ticket.
    const extra = [assignee, user].filter((p): p is Person => p !== null);
    const all = new Map([...(people.data ?? []), ...extra].map((p) => [p.id, p.full_name]));
    return (
      <Select
        label="Assigned to"
        value={assignee?.id ?? ""}
        disabled={disabled}
        onChange={(id) => assign(id || null)}
        options={[{ value: "", label: "Nobody" }, ...[...all].map(([value, label]) => ({ value, label }))]}
      />
    );
  }
  return (
    <div className="text-sm">
      <p className="text-ink-2">Assigned to</p>
      <div className="mt-1.5 flex items-center justify-between gap-3">
        <p>{assignee?.full_name ?? "Nobody"}</p>
        {can("tickets.write") && (!assignee || assignee.id === user?.id) && (
          <button
            type="button"
            disabled={disabled}
            onClick={() => assign(assignee ? null : (user?.id ?? null))}
            className={buttonStyle}
          >
            {assignee ? "Release" : "Assign to me"}
          </button>
        )}
      </div>
    </div>
  );
}
