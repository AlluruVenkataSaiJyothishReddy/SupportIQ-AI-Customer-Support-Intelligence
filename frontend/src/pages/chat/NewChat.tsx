import { api } from "../../api/client";
import type { TicketDetail } from "../../api/types";
import { useChange } from "../../change";
import { DialogForm, Notice, Select, fieldStyle } from "../../components/ui";
import { useDataset } from "../../dataset";

export function NewChat({ onClose, onCreated }: { onClose: () => void; onCreated: (ticketId: string) => void }) {
  const { dataset } = useDataset();
  const demo = dataset === "demo";
  const create = useChange((body: object) => api<TicketDetail>("/tickets", { method: "POST", body }));
  return (
    <DialogForm
      title="New chat"
      action="Start chat"
      onClose={onClose}
      onSubmit={async (form) => {
        const ticket = await create.mutateAsync({
          customer_name: demo ? "Demo Customer" : form.get("name"),
          customer_email: demo ? "demo.customer@example.com" : form.get("email"),
          subject: "Chat with the assistant",
          description: "Started on the chat page.",
          channel: "chat",
          order_reference: form.get("order") || null,
          dataset,
        });
        onCreated(ticket.id);
      }}
    >
      <Notice>
        {demo
          ? "You chat as an invented customer. The assistant uses the demo help articles."
          : "You chat as the customer. The assistant uses your live documents from the Knowledge Base."}
      </Notice>
      {demo ? (
        <Select
          name="order"
          label="Invented order"
          options={[
            { value: "ORD-90001", label: "ORD-90001: delivered, $89.99" },
            { value: "ORD-90002", label: "ORD-90002: not shipped yet, $240.00" },
            { value: "ORD-90003", label: "ORD-90003: delivered, $34.50" },
            { value: "", label: "No order" },
          ]}
        />
      ) : (
        <>
          <label className="block text-ink-2 text-sm">
            Customer name
            <input name="name" required minLength={2} maxLength={200} className={fieldStyle} />
          </label>
          <label className="block text-ink-2 text-sm">
            Customer email
            <input name="email" type="email" required className={fieldStyle} />
          </label>
          <label className="block text-ink-2 text-sm">
            Order number (optional)
            <input
              name="order"
              pattern="ORD-[0-9]{1,12}(-[0-9]{1,12})?"
              title="For example ORD-1001"
              className={fieldStyle}
            />
          </label>
        </>
      )}
    </DialogForm>
  );
}
