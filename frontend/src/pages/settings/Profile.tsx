import { type FormEvent, useState } from "react";
import { api } from "../../api/client";
import { useSession } from "../../auth/session";
import { useChange } from "../../change";
import { Card, fieldStyle, primaryStyle } from "../../components/ui";
import { words } from "../../format";
import { MIN_PASSWORD } from "../../password";

const ABILITIES: Record<string, string> = {
  "tickets.read": "See tickets and conversations",
  "tickets.write": "Work on tickets",
  "tickets.assign": "Assign tickets to other people",
  "orders.read": "See order status",
  "approvals.request": "Ask for refunds and cancellations",
  "approvals.read_own": "See your own requests",
  "approvals.read_all": "See everyone's requests",
  "approvals.decide.cancel_order": "Decide cancellations",
  "approvals.decide.refund": "Decide refunds",
  "approvals.decide.refund_unlimited": "Decide refunds of any size",
  "operations.resolve": "Settle operations whose outcome is unknown",
  "analytics.read": "See the dashboard figures",
  "analytics.agents": "See results for each agent",
  "knowledge.read": "Read the knowledge base",
  "knowledge.manage": "Add and delete knowledge documents",
  "ai.use": "Use the chatbot and AI suggestions",
  "reports.read": "Open and download reports",
  "security.scan": "Check text for prompt injection",
  "audit.read": "Read the audit log and system settings",
  "users.manage": "Manage accounts",
};

export function Profile() {
  const { user } = useSession();
  if (!user) return null;
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Card title="Profile">
        <dl className="space-y-3 text-sm">
          {[
            ["Name", user.full_name],
            ["Email", user.email],
            ["Role", user.roles.map(words).join(", ")],
          ].map(([label, value]) => (
            <div key={label} className="flex justify-between gap-4">
              <dt className="text-ink-2">{label}</dt>
              <dd className="break-all text-right">{value}</dd>
            </div>
          ))}
        </dl>
        <h3 className="mt-6 mb-2 font-medium text-sm">What your role can do</h3>
        <ul className="list-disc space-y-1 pl-5 text-ink-2 text-sm">
          {user.permissions.map((p) => (
            <li key={p}>{ABILITIES[p] ?? p}</li>
          ))}
        </ul>
        <p className="mt-3 text-ink-3 text-xs">Nobody can decide their own request, whatever their role.</p>
      </Card>
      <Card title="Change password">
        <PasswordForm />
      </Card>
    </div>
  );
}

function PasswordForm() {
  const [problem, setProblem] = useState<string | null>(null);
  const change = useChange((body: object) => api("/auth/password", { method: "POST", body }));

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const element = event.currentTarget;
    const form = new FormData(element);
    if (form.get("new_password") !== form.get("repeat")) {
      setProblem("The new passwords do not match.");
      return;
    }
    setProblem(null);
    change.mutate(
      { current_password: form.get("current_password"), new_password: form.get("new_password") },
      { onSuccess: () => element.reset() },
    );
  }

  const error = problem ?? change.error?.message;
  return (
    <form onSubmit={submit} className="space-y-4">
      <label className="block text-ink-2 text-sm">
        Current password
        <input name="current_password" type="password" autoComplete="current-password" required className={fieldStyle} />
      </label>
      <label className="block text-ink-2 text-sm">
        New password, at least {MIN_PASSWORD} characters
        <input
          name="new_password"
          type="password"
          autoComplete="new-password"
          required
          minLength={MIN_PASSWORD}
          maxLength={256}
          className={fieldStyle}
        />
      </label>
      <label className="block text-ink-2 text-sm">
        New password again
        <input name="repeat" type="password" autoComplete="new-password" required className={fieldStyle} />
      </label>
      {error ? (
        <p role="alert" className="text-critical text-sm">
          {error}
        </p>
      ) : (
        change.isSuccess && (
          <p role="status" className="text-good text-sm">
            Password changed. You have been signed out everywhere else.
          </p>
        )
      )}
      <button type="submit" disabled={change.isPending} className={primaryStyle}>
        {change.isPending ? "Changing…" : "Change password"}
      </button>
    </form>
  );
}
