import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "../../api/client";
import type { Approval, Order, TicketDetail } from "../../api/types";
import { useSession } from "../../auth/session";
import { useChange } from "../../change";
import { Card, DialogForm, ErrorState, Loading, Notice, buttonStyle, fieldStyle } from "../../components/ui";
import { money, words } from "../../format";
import { ApprovalItem, WHERE } from "./ApprovalItem";

/** The ticket's order, and the refunds and cancellations people have asked for. */
export function OrderCard({ ticket }: { ticket: TicketDetail }) {
  const { can } = useSession();
  const reference = ticket.order_reference;
  const order = useQuery({
    queryKey: ["order", ticket.id],
    queryFn: () => api<Order>(`/tickets/${ticket.id}/order`),
    enabled: reference !== null && can("orders.read"),
  });
  const requests = useQuery({
    queryKey: ["approvals", { ticket: ticket.id }],
    queryFn: () => api<Approval[]>("/approvals", { query: { ticket_id: ticket.id } }),
    enabled: reference !== null,
  });
  const [asking, setAsking] = useState<"refund" | "cancel_order" | null>(null);
  if (!reference) return null;

  const mayAsk = can("approvals.request") && ticket.status !== "resolved" && order.data;
  return (
    <Card title={`Order ${reference}`}>
      {can("orders.read") &&
        (order.data ? (
          <>
            {!order.data.is_real && <p className="-mt-2 mb-3 text-warning text-xs">{WHERE[order.data.mode]}</p>}
            <dl className="grid grid-cols-3 gap-3 text-sm">
              <div>
                <dt className="text-ink-3">Status</dt>
                <dd>{words(order.data.status)}</dd>
              </div>
              <div>
                <dt className="text-ink-3">Total</dt>
                <dd>{money(order.data.total, order.data.currency)}</dd>
              </div>
              <div>
                <dt className="text-ink-3">Can be refunded</dt>
                <dd>{money(order.data.refundable, order.data.currency)}</dd>
              </div>
            </dl>
          </>
        ) : order.error ? (
          <ErrorState error={order.error} retry={() => void order.refetch()} />
        ) : (
          <Loading />
        ))}
      {mayAsk && (
        <div className="mt-4 flex flex-wrap gap-3">
          <button
            type="button"
            disabled={Number(mayAsk.refundable) <= 0}
            onClick={() => setAsking("refund")}
            className={buttonStyle}
          >
            Request refund
          </button>
          <button
            type="button"
            disabled={!mayAsk.can_cancel}
            onClick={() => setAsking("cancel_order")}
            className={buttonStyle}
          >
            Request cancellation
          </button>
        </div>
      )}
      {requests.error && <ErrorState error={requests.error} retry={() => void requests.refetch()} />}
      {requests.data && requests.data.length > 0 && (
        <ul className="mt-5 space-y-4">
          {requests.data.map((approval) => (
            <ApprovalItem key={approval.id} approval={approval} />
          ))}
        </ul>
      )}
      {asking && order.data && (
        <RequestAction ticket={ticket} order={order.data} action={asking} onClose={() => setAsking(null)} />
      )}
    </Card>
  );
}

function RequestAction({
  ticket,
  order,
  action,
  onClose,
}: {
  ticket: TicketDetail;
  order: Order;
  action: "refund" | "cancel_order";
  onClose: () => void;
}) {
  const send = useChange((request: object) =>
    api("/approvals", { method: "POST", body: { ticket_id: ticket.id, request } }),
  );
  const refund = action === "refund";
  return (
    <DialogForm
      title={refund ? `Request a refund on ${order.reference}` : `Request cancelling ${order.reference}`}
      action="Send for approval"
      onClose={onClose}
      onSubmit={(form) =>
        send.mutateAsync({ action, order_reference: order.reference, ...Object.fromEntries(form) })
      }
    >
      <Notice>Nothing happens until someone else approves this.</Notice>
      {refund && (
        <label className="block text-ink-2 text-sm">
          Amount in {order.currency}, up to {money(order.refundable, order.currency)}
          <input
            name="amount"
            type="number"
            inputMode="decimal"
            required
            min="0.01"
            max={order.refundable}
            step="0.01"
            className={fieldStyle}
          />
        </label>
      )}
      <label className="block text-ink-2 text-sm">
        Reason
        <textarea name="reason" required minLength={3} maxLength={500} rows={3} className={`${fieldStyle} py-2`} />
      </label>
    </DialogForm>
  );
}
