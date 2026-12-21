import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { api } from "../../api/client";
import type { Evaluation, SystemStatus } from "../../api/types";
import { Badge, Card, Empty, Pending } from "../../components/ui";
import { money, shortDate, words } from "../../format";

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

const NAMES: Record<string, string> = {
  retrieval: "Finding the right passage",
  answer_quality: "Answering from the documents",
  classification: "Category and priority",
};

function Quality() {
  const results = useQuery({ queryKey: ["evaluations"], queryFn: () => api<Evaluation[]>("/ai/evaluations") });
  return (
    <Card title="Measured AI quality">
      {!results.data ? (
        <Pending query={results} />
      ) : results.data.length === 0 ? (
        <Empty>Not measured yet. Run the evaluate-ai command on the server.</Empty>
      ) : (
        <div className="space-y-5 text-sm">
          {results.data.map((r) => (
            <div key={r.kind}>
              <h3 className="mb-2 font-medium">{NAMES[r.kind] ?? words(r.kind)}</h3>
              {r.scores ? (
                <>
                  <Facts
                    rows={Object.entries(r.scores)
                      .filter(([name]) => !["answerable", "off_topic"].includes(name))
                      .map(([name, value]) => [words(name), `${value}%`])}
                  />
                  <p className="mt-2 text-ink-3 text-xs">
                    {r.sample_count} fixed test questions, {shortDate(r.created_at)}, {r.model}
                  </p>
                </>
              ) : (
                <p className="text-ink-2">
                  {r.status === "failed" ? "Failed" : "Not measured"}: {r.status_reason}.
                </p>
              )}
            </div>
          ))}
          <p className="text-ink-3 text-xs">A small test on invented articles. Real questions will score differently.</p>
        </div>
      )}
    </Card>
  );
}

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
              ["Chatbot and suggestions", s.chat_model],
              ["Prompt-injection check", s.security_model],
              ["Requests for each person", `${s.ai_requests_per_minute} a minute`],
            ]}
          />
          {!s.ai_configured && (
            <p className="mt-4 text-ink-3 text-xs">
              Without a key the chatbot and suggestions are off. Text that the fixed rules do not block is marked
              “unknown”, never safe.
            </p>
          )}
        </Card>
        <Quality />
        <Card title="Business integrations">
          <Facts
            rows={[
              ["Orders, refunds and cancellations", <Badge tone="info">{words(s.operations_mode)}</Badge>],
              ["Email", off],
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
