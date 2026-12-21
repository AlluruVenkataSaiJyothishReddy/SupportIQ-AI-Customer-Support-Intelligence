import { useState } from "react";
import { api } from "../../api/client";
import type { ManagedUser } from "../../api/types";
import { useChange } from "../../change";
import { Card, DialogForm, Notice, Select, buttonStyle } from "../../components/ui";
import { dateTime } from "../../format";
import { useSignUps } from "../../users";
import { ROLES } from "./roles";

export function SignUps() {
  const waiting = useSignUps();
  const [open, setOpen] = useState<{ user: ManagedUser; approve: boolean } | null>(null);
  const approve = useChange(({ id, role }: { id: string; role: string }) =>
    api(`/users/${id}`, { method: "PATCH", body: { role, is_active: true } }),
  );
  const decline = useChange((id: string) => api(`/users/${id}`, { method: "DELETE" }));
  if (waiting.length === 0 && !open) return null;
  return (
    <Card title="Waiting for an account">
      <ul className="space-y-3">
        {waiting.map((user) => (
          <li
            key={user.id}
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-page/40 p-4 text-sm"
          >
            <div className="min-w-0">
              <p className="break-words font-medium">{user.full_name}</p>
              <p className="break-all text-ink-2">{user.email}</p>
              <p className="text-ink-3 text-xs">Signed up on {dateTime(user.created_at)}</p>
            </div>
            <div className="flex gap-3">
              <button
                type="button"
                aria-label={`Approve ${user.full_name}…`}
                onClick={() => setOpen({ user, approve: true })}
                className={buttonStyle}
              >
                Approve…
              </button>
              <button
                type="button"
                aria-label={`Decline ${user.full_name}…`}
                onClick={() => setOpen({ user, approve: false })}
                className={buttonStyle}
              >
                Decline…
              </button>
            </div>
          </li>
        ))}
      </ul>
      {open?.approve && (
        <DialogForm
          title={`Give ${open.user.full_name} an account?`}
          action="Approve"
          onClose={() => setOpen(null)}
          onSubmit={(form) => approve.mutateAsync({ id: open.user.id, role: String(form.get("role")) })}
        >
          <Notice tone="warning">
            They will see customer data. The address {open.user.email} has not been checked, so make sure you
            know this person.
          </Notice>
          <Select name="role" label="Role" options={ROLES} />
          <p className="text-ink-3 text-xs">No email is sent. Tell them they can sign in now.</p>
        </DialogForm>
      )}
      {open && !open.approve && (
        <DialogForm
          title={`Decline ${open.user.full_name}?`}
          action="Decline"
          onClose={() => setOpen(null)}
          onSubmit={() => decline.mutateAsync(open.user.id)}
        >
          <p className="text-ink-2 text-sm">Their request is deleted. They are not told, and can sign up again.</p>
        </DialogForm>
      )}
    </Card>
  );
}
