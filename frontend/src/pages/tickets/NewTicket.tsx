import { useNavigate } from "react-router";
import { api } from "../../api/client";
import type { TicketDetail } from "../../api/types";
import { useChange } from "../../change";
import { DialogForm, Notice, Select, fieldStyle } from "../../components/ui";
import { useDataset } from "../../dataset";
import { CATEGORIES, CHANNELS, PRIORITIES } from "./options";

export function NewTicket({ onClose }: { onClose: () => void }) {
  const { choose } = useDataset();
  const navigate = useNavigate();
  const create = useChange((body: object) => api<TicketDetail>("/tickets", { method: "POST", body }));
  return (
    <DialogForm
      title="New ticket"
      action="Create ticket"
      onClose={onClose}
      onSubmit={async (form) => {
        const { order_reference, ...rest } = Object.fromEntries(form);
        const ticket = await create.mutateAsync({ ...rest, order_reference: order_reference || null });
        choose("live");
        void navigate(`/tickets/${ticket.id}`);
      }}
    >
      <Notice>This is saved as live data, separate from the demo tickets.</Notice>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className="text-ink-2 text-sm">
          Customer name
          <input name="customer_name" required minLength={2} maxLength={200} className={fieldStyle} />
        </label>
        <label className="text-ink-2 text-sm">
          Customer email
          <input name="customer_email" type="email" required className={fieldStyle} />
        </label>
      </div>
      <label className="block text-ink-2 text-sm">
        Subject
        <input name="subject" required minLength={2} maxLength={200} className={fieldStyle} />
      </label>
      <label className="block text-ink-2 text-sm">
        What happened
        <textarea name="description" required minLength={2} maxLength={8000} rows={4} className={`${fieldStyle} py-2`} />
      </label>
      <div className="grid gap-4 sm:grid-cols-2">
        <Select name="category" label="Category" defaultValue="other" options={CATEGORIES} />
        <Select name="priority" label="Priority" defaultValue="medium" options={PRIORITIES} />
        <Select name="channel" label="Came in by" options={CHANNELS} />
        <label className="text-ink-2 text-sm">
          Order number (optional)
          <input
            name="order_reference"
            pattern="ORD-[0-9]{1,12}(-[0-9]{1,12})?"
            title="For example ORD-1001"
            placeholder="ORD-1001"
            className={fieldStyle}
          />
        </label>
      </div>
    </DialogForm>
  );
}
