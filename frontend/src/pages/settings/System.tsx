import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { api } from "../../api/client";
import type { SystemStatus } from "../../api/types";
import { Badge, Card, Pending } from "../../components/ui";
import { money, words } from "../../format";

function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="space-y-3 text-sm">
      {rows.map(([label, value]) => (
        <div key={label} className="flex justify-between gap-4">
          <dt className="text-ink-2">{label}</dt>
          <dd className="break-words text-right">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

const MODES: Record<string, string> = {
  demo: "Refunds and cancellations are simulated. Nothing leaves SupportIQ.",
  sandbox: "Refunds and cancellations go to a separate test system. No real money moves.",
};

export function System() {
  const status = useQuery({ queryKey: ["system"], queryFn: () => api<SystemStatus>("/system/status") });
  if (!status.data) return <Pending query={status} />;
  const s = status.data;
  const off = <Badge tone="neutral">Not built yet</Badge>;
  return (
    <>
      <p className="mb-5 text-ink-2 text-sm">
        These are read-only here. They are set in <code>backend/.env</code> on the server, so a stolen
        sign-in cannot change them. Keys are never shown.
      </p>
      <div className="grid gap-5 lg:grid-cols-2">
        <Card title="AI">
          <Facts
            rows={[
              [
                "AI provider key",
                s.ai_configured ? <Badge tone="good">Set</Badge> : <Badge tone="warning">Not set</Badge>,
              ],
              ["Prompt-injection model", s.security_model],
              ["Waits for an answer", `${s.security_timeout_seconds} seconds`],
              ["Chatbot, suggestions and classification", off],
            ]}
          />
          {!s.ai_configured && (
            <p className="mt-4 text-ink-3 text-xs">
              Without a key, text that the fixed rules do not block is marked “unknown”, never safe, and AI
              cannot propose refunds or cancellations.
            </p>
          )}
        </Card>
        <Card title="Business integrations">
          <Facts
            rows={[
              ["Orders, refunds and cancellations", <Badge tone="info">{words(s.operations_mode)}</Badge>],
              ["Email", off],
              ["Chat", off],
            ]}
          />
          <p className="mt-4 text-ink-3 text-xs">{MODES[s.operations_mode]}</p>
        </Card>
        <Card title="Approvals">
          <Facts
            rows={[
              ["Largest refund a reviewer can approve", money(s.reviewer_refund_limit)],
              ["Largest refund anyone can request", money(s.max_refund_amount)],
              ["Requests expire after", `${s.approval_ttl_minutes} minutes`],
            ]}
          />
        </Card>
        <Card title="Signing in">
          <Facts
            rows={[
              ["Signed out when idle for", `${s.session_minutes} minutes`],
              ["Signed out in any case after", `${s.session_max_hours} hours`],
              ["Account locks after", `${s.max_failed_logins} wrong passwords`],
              ["Lock lasts", `${s.lockout_minutes} minutes`],
            ]}
          />
        </Card>
      </div>
    </>
  );
}
