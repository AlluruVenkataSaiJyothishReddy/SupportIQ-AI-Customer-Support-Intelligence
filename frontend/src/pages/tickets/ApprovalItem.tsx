import { useState } from "react";
import { Link } from "react-router";
import { api } from "../../api/client";
import type { Approval, Operation } from "../../api/types";
import { useSession } from "../../auth/session";
import { useChange } from "../../change";
import { Badge, DialogForm, Notice, Select, type Tone, buttonStyle, fieldStyle } from "../../components/ui";
import { dateTime, money, words } from "../../format";

/** What a business operation can affect in each mode. */
export const WHERE: Record<string, string> = {
  demo: "Simulation: the order is invented and no money can move.",
  sandbox: "Test system: a test order changes, but no real money can move.",
  production: "Real order: approving this has real effects.",
};
const STATUS: Record<string, Tone> = { pending: "warning", approved: "info", rejected: "neutral", expired: "neutral" };

function outcome({ status, mode }: Operation): { tone: Tone; label: string; text: string } {
  switch (status) {
    case "simulated":
      return { tone: "info", label: "Simulated", text: "This was a simulation. No order was changed and no money moved." };
    case "confirmed":
      return mode === "production"
        ? { tone: "good", label: "Confirmed", text: "The provider confirmed it." }
        : { tone: "good", label: "Confirmed by test system", text: "The test system changed its test order. No real money moved." };
    case "failed":
      return { tone: "critical", label: "Not done", text: "The provider did not do this." };
    case "unknown":
      return {
        tone: "critical",
        label: "Outcome unknown",
        text: "It may or may not have happened. Find out before asking again.",
      };
    default:
      return { tone: "warning", label: "No result yet", text: "It was started, but no result has been recorded." };
  }
}

export function summary({ action, arguments: args }: Approval): string {
  return action === "refund"
    ? `Refund ${money(args.amount ?? 0, args.currency)} on ${args.order_reference}`
    : `Cancel order ${args.order_reference}`;
}

export function ApprovalItem({ approval, showTicket }: { approval: Approval; showTicket?: boolean }) {
  const [deciding, setDeciding] = useState<"approve" | "reject" | null>(null);
  const decide = useChange((body: object) =>
    api(`/approvals/${approval.id}/decision`, { method: "POST", body }),
  );
  const { operation } = approval;
  const pending = approval.status === "pending";
  return (
    <li className="rounded-xl border border-line bg-page/40 p-4 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-medium">{summary(approval)}</h3>
        <Badge tone={STATUS[approval.status] ?? "neutral"}>
          {pending ? "Waiting for approval" : words(approval.status)}
        </Badge>
      </div>
      {showTicket && (
        <p className="mt-1 text-ink-2">
          <Link to={`/tickets/${approval.ticket_id}`} className="text-accent-soft underline underline-offset-2">
            {approval.ticket_reference}
          </Link>{" "}
          {approval.ticket_subject} · {approval.customer_name}
        </p>
      )}
      <p className="mt-2 break-words">“{approval.arguments.reason}”</p>
      <p className="mt-1 text-ink-3 text-xs">
        Asked for by {approval.proposed_by_ai ? "AI, for " : ""}
        {approval.requested_by_name} on {dateTime(approval.created_at)}
        {pending && ` · expires ${dateTime(approval.expires_at)}`}
        {approval.reviewer_name &&
          approval.decided_at &&
          ` · ${approval.status} by ${approval.reviewer_name} on ${dateTime(approval.decided_at)}`}
      </p>
      {approval.decision_note && <p className="mt-1 break-words text-ink-2">Note: {approval.decision_note}</p>}
      {operation && <Outcome operation={operation} />}
      {pending &&
        (approval.cannot_decide ? (
          <p className="mt-3 text-ink-3 text-xs">{approval.cannot_decide}.</p>
        ) : (
          <div className="mt-3 flex gap-3">
            <button type="button" onClick={() => setDeciding("approve")} className={buttonStyle}>
              Approve…
            </button>
            <button type="button" onClick={() => setDeciding("reject")} className={buttonStyle}>
              Reject…
            </button>
          </div>
        ))}
      {deciding && (
        <DialogForm
          title={deciding === "approve" ? "Approve this request?" : "Reject this request?"}
          action={deciding === "approve" ? "Approve" : "Reject"}
          onClose={() => setDeciding(null)}
          onSubmit={(form) =>
            decide.mutateAsync({ decision: deciding, note: String(form.get("note")).trim() || null })
          }
        >
          <p>
            <strong className="font-semibold">{summary(approval)}</strong>, for {approval.customer_name}
          </p>
          {deciding === "approve" && <Notice tone="warning">{WHERE[approval.mode]}</Notice>}
          <label className="block text-ink-2 text-sm">
            Note (optional)
            <textarea name="note" maxLength={1000} rows={2} className={`${fieldStyle} py-2`} />
          </label>
        </DialogForm>
      )}
    </li>
  );
}

function Outcome({ operation }: { operation: Operation }) {
  const { can } = useSession();
  const [recording, setRecording] = useState(false);
  const check = useChange(() => api(`/operations/${operation.id}/check`, { method: "POST" }));
  const resolve = useChange((body: object) =>
    api(`/operations/${operation.id}/resolve`, { method: "POST", body }),
  );
  const { tone, label, text } = outcome(operation);
  const unsettled = ["unknown", "pending"].includes(operation.status);
  return (
    <div className="mt-3 border-line border-t pt-3">
      <p className="flex flex-wrap items-center gap-2">
        <Badge tone={tone}>{label}</Badge>
        <span className="text-ink-2">{text}</span>
      </p>
      {operation.status === "failed" && operation.detail && (
        <p className="mt-1 text-ink-3 text-xs">{operation.detail}</p>
      )}
      {unsettled && can("operations.resolve") && (
        <>
          <div className="mt-3 flex flex-wrap gap-3">
            <button type="button" disabled={check.isPending} onClick={() => check.mutate(undefined)} className={buttonStyle}>
              {check.isPending ? "Asking…" : "Ask the provider"}
            </button>
            <button type="button" onClick={() => setRecording(true)} className={buttonStyle}>
              Record outcome…
            </button>
          </div>
          {check.error && (
            <p role="alert" className="mt-2 text-critical">
              {check.error.message}
            </p>
          )}
        </>
      )}
      {recording && (
        <DialogForm
          title="Record what happened"
          action="Record outcome"
          onClose={() => setRecording(false)}
          onSubmit={(form) => resolve.mutateAsync(Object.fromEntries(form))}
        >
          <Notice tone="warning">Only do this after checking with the provider yourself. It is logged under your name.</Notice>
          <Select
            name="outcome"
            label="Outcome"
            options={[
              { value: "failed", label: "It did not happen" },
              { value: "confirmed", label: "It happened" },
            ]}
          />
          <label className="block text-ink-2 text-sm">
            How do you know?
            <textarea name="evidence" required minLength={10} maxLength={1000} rows={3} className={`${fieldStyle} py-2`} />
          </label>
        </DialogForm>
      )}
    </div>
  );
}
