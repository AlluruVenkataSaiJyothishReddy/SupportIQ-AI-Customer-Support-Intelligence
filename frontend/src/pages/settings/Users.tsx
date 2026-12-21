import { useQuery } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { api } from "../../api/client";
import type { ManagedUser } from "../../api/types";
import { useSession } from "../../auth/session";
import { useChange } from "../../change";
import {
  Badge,
  Card,
  DialogForm,
  Pending,
  Select,
  TableHead,
  TableScroll,
  buttonStyle,
  fieldStyle,
  primaryStyle,
} from "../../components/ui";
import { words } from "../../format";

const ROLES = [
  { value: "agent", label: "Agent", does: "Works on tickets and asks for refunds and cancellations." },
  { value: "reviewer", label: "Reviewer", does: "Decides cancellations, and refunds up to a set limit." },
  { value: "manager", label: "Manager", does: "Everything agents and reviewers do, with no refund limit, plus reports." },
  { value: "admin", label: "Admin", does: "Manages accounts and reads the audit log. Cannot decide refunds." },
];

export function Users() {
  const { user: me } = useSession();
  const users = useQuery({ queryKey: ["users"], queryFn: () => api<ManagedUser[]>("/users") });
  const update = useChange(({ id, ...body }: { id: string; role?: string; is_active?: boolean }) =>
    api(`/users/${id}`, { method: "PATCH", body }),
  );
  const create = useChange((body: object) => api("/users", { method: "POST", body }));
  const [adding, setAdding] = useState(false);
  const [closing, setClosing] = useState<ManagedUser | null>(null);

  return (
    <div className="space-y-5">
      <Card
        title="Users"
        action={
          <button type="button" onClick={() => setAdding(true)} className={primaryStyle}>
            <Plus aria-hidden className="size-4" /> Add user
          </button>
        }
      >
        {update.error && !closing && (
          <p role="alert" className="mb-4 text-critical text-sm">
            {update.error.message}
          </p>
        )}
        {users.data ? (
          <TableScroll label="Users">
            <table className="w-full min-w-[40rem] text-left text-sm">
              <TableHead columns={["Name", "Email", "Role", "Account"]} />
              <tbody>
                {users.data.map((u) => {
                  const self = u.id === me?.id;
                  return (
                    <tr key={u.id} className="border-line border-t">
                      <td className="py-2.5 pr-4">
                        {u.full_name} {self && <span className="text-ink-3">(you)</span>}{" "}
                        {u.is_demo && <Badge tone="warning">Demo</Badge>}
                      </td>
                      <td className="pr-4 text-ink-2">{u.email}</td>
                      <td className="pr-4">
                        {self ? (
                          words(u.roles.join(", "))
                        ) : (
                          <select
                            aria-label={`Role of ${u.full_name}`}
                            value={u.roles[0] ?? ""}
                            disabled={update.isPending}
                            onChange={(event) => update.mutate({ id: u.id, role: event.target.value })}
                            className="min-h-9 rounded-lg border border-line bg-page px-2"
                          >
                            {ROLES.map((r) => (
                              <option key={r.value} value={r.value}>
                                {r.label}
                              </option>
                            ))}
                          </select>
                        )}
                      </td>
                      <td>
                        <span className="flex items-center gap-3">
                          <Badge tone={u.is_active ? "good" : "neutral"}>{u.is_active ? "Active" : "Deactivated"}</Badge>
                          {!self && (
                            <button
                              type="button"
                              aria-label={`${u.is_active ? "Deactivate" : "Reactivate"} ${u.full_name}`}
                              disabled={update.isPending}
                              onClick={() => (u.is_active ? setClosing(u) : update.mutate({ id: u.id, is_active: true }))}
                              className={buttonStyle}
                            >
                              {u.is_active ? "Deactivate" : "Reactivate"}
                            </button>
                          )}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </TableScroll>
        ) : (
          <Pending query={users} />
        )}
      </Card>
      <Card title="Roles">
        <dl className="space-y-3 text-sm">
          {ROLES.map((r) => (
            <div key={r.value} className="grid gap-1 sm:grid-cols-[7rem_1fr]">
              <dt className="font-medium">{r.label}</dt>
              <dd className="text-ink-2">{r.does}</dd>
            </div>
          ))}
        </dl>
      </Card>
      {adding && (
        <DialogForm
          title="Add user"
          action="Add user"
          onClose={() => setAdding(false)}
          onSubmit={(form) => create.mutateAsync(Object.fromEntries(form))}
        >
          <label className="block text-ink-2 text-sm">
            Name
            <input name="full_name" required minLength={2} maxLength={200} className={fieldStyle} />
          </label>
          <label className="block text-ink-2 text-sm">
            Email
            <input name="email" type="email" required autoComplete="off" className={fieldStyle} />
          </label>
          <label className="block text-ink-2 text-sm">
            First password, at least 12 characters
            <input
              name="password"
              type="password"
              required
              minLength={12}
              maxLength={256}
              autoComplete="new-password"
              className={fieldStyle}
            />
          </label>
          <Select name="role" label="Role" options={ROLES} />
          <p className="text-ink-3 text-xs">
            No email is sent. Pass the password on yourself, and ask them to change it after signing in.
          </p>
        </DialogForm>
      )}
      {closing && (
        <DialogForm
          title={`Deactivate ${closing.full_name}?`}
          action="Deactivate"
          onClose={() => setClosing(null)}
          onSubmit={() => update.mutateAsync({ id: closing.id, is_active: false })}
        >
          <p className="text-ink-2 text-sm">
            They are signed out everywhere and cannot sign in again until you reactivate the account. Their
            tickets and history stay.
          </p>
        </DialogForm>
      )}
    </div>
  );
}
