import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { App, createQueryClient } from "../App";
import type { Approval, ApprovalFigures, Overview, TicketDetail, User } from "../api/types";

export const manager: User = {
  id: "u1",
  email: "manager@example.com",
  full_name: "Morgan Manager",
  roles: ["manager"],
  permissions: [
    "ai.use",
    "knowledge.manage",
    "knowledge.read",
    "analytics.read",
    "analytics.agents",
    "approvals.decide.cancel_order",
    "approvals.decide.refund",
    "approvals.read_all",
    "approvals.request",
    "audit.read",
    "operations.resolve",
    "orders.read",
    "reports.read",
    "security.scan",
    "tickets.assign",
    "tickets.read",
    "tickets.write",
  ],
  is_demo: false,
};

export const agent: User = {
  ...manager,
  id: "u2",
  full_name: "Alex Agent",
  roles: ["agent"],
  permissions: ["ai.use", "knowledge.read", "analytics.read", "approvals.read_own", "approvals.request", "orders.read", "tickets.read", "tickets.write"],
};

export const row = { handled: 10, resolved: 9, resolution_rate: 90, first_reply_minutes: 56, satisfaction: 80 };

export const overview: Overview = {
  dataset: "demo",
  period: { start: "2026-11-01T00:00:00Z", end: "2026-12-21T00:00:00Z", bucket: "month" },
  satisfaction: { value: 74.6, change: -3.2, sample: 41 },
  ai_resolution: { value: 40, change: 5, sample: 80 },
  first_reply_minutes: { value: 72, change: -12, sample: 90 },
  backlog: 17,
  backlog_high_priority: 6,
  health: {
    score: 779,
    parts: { satisfaction: 74.6, sentiment: 70, no_escalation: 96 },
    weights: { satisfaction: 0.5, sentiment: 0.3, no_escalation: 0.2 },
    open_tickets: 17,
    at_risk: 5,
  },
  conversations: [
    { start: "2026-11-01", ai: 42, human: 49 },
    { start: "2026-12-01", ai: 31, human: 36 },
  ],
  categories: [
    { category: "billing", count: 3 },
    { category: "feature_request", count: 1 },
  ],
  ai: { ...row, name: "AI assistant", first_reply_minutes: 0.5 },
  team: { ...row, name: "All agents" },
  agents: [{ ...row, name: "Priya Raman" }],
  agent_names_visible: true,
};

export const ticket: TicketDetail = {
  id: "t1",
  reference: "TCK-1001",
  created_at: "2026-12-20T10:00:00Z",
  subject: "Charged twice this month",
  customer: { id: "c1", name: "Ava Hart", company: null },
  assignee: null,
  sentiment: "negative",
  category: "billing",
  priority: "urgent",
  status: "waiting_on_customer",
  ai_involvement: "assisted",
  is_demo: true,
  description: "",
  channel: "email",
  order_reference: "ORD-1001",
  customer_email: "ava@example.com",
  first_response_at: null,
  resolved_at: null,
  resolved_by: null,
  csat_score: null,
  events: [{ occurred_at: "2026-12-20T10:00:00Z", actor: "System", event: "created", detail: {} }],
  messages: [
    { id: "m1", created_at: "2026-12-20T10:00:00Z", sender: "customer", author: "Ava Hart", body: "I paid twice", sentiment: null, citations: [] },
  ],
};

export const approval: Approval = {
  id: "a1",
  ticket_id: "t1",
  action: "refund",
  mode: "demo",
  arguments: { order_reference: "ORD-1001", reason: "charged twice", amount: "50.00", currency: "USD" },
  status: "pending",
  created_at: "2026-12-20T10:00:00Z",
  expires_at: "2026-12-20T11:00:00Z",
  proposed_by_ai: false,
  decided_at: null,
  decision_note: null,
  operation: null,
  ticket_reference: "TCK-1001",
  ticket_subject: "Charged twice this month",
  customer_name: "Ava Hart",
  is_demo: true,
  requested_by_name: "Alex Agent",
  reviewer_name: null,
  cannot_decide: null,
};

export const approvalFigures: ApprovalFigures = {
  waiting: 0,
  waiting_for_you: 0,
  unsettled: 0,
  requested: 0,
  requested_by_ai: 0,
  approved: 0,
  rejected: 0,
  expired: 0,
  median_decision_minutes: null,
  refunds: [],
};

const order = {
  mode: "demo",
  is_real: false,
  reference: "ORD-1001",
  status: "processing",
  total: "120.00",
  refundable: "120.00",
  currency: "USD",
  can_cancel: true,
};
const period = { start: "2026-11-01T00:00:00Z", end: "2026-12-21T00:00:00Z", bucket: "month" };

type Reply = { status?: number; body?: unknown; headers?: Record<string, string> };

/** Fake API. Keys look like "GET /auth/me"; a function receives the request's URL and body. */
export function serve(routes: Record<string, Reply | ((url: URL, body: unknown) => Reply)>) {
  const all: typeof routes = {
    "GET /auth/me": { body: manager },
    "GET /analytics/overview": { body: overview },
    "GET /ai/status": { body: { ready: true } },
    "GET /knowledge/documents": { body: [] },
    "GET /datasets": { body: { default: "demo" } },
    "GET /tickets": { body: { total: 1, items: [ticket] } },
    "GET /tickets/t1": { body: ticket },
    "GET /tickets/t1/order": { body: order },
    "GET /assignable-users": { body: [{ id: "u2", full_name: "Alex Agent" }] },
    "GET /approvals": { body: [] },
    "GET /approvals/figures": { body: approvalFigures },
    "GET /conversations": { body: { total: 0, items: [] } },
    "GET /analytics/sentiment": {
      body: {
        period,
        assessed: 10,
        not_assessed: 2,
        points: [
          { start: "2026-11-01", positive: 1, neutral: 2, negative: 3 },
          { start: "2026-12-01", positive: 1, neutral: 3, negative: 0 },
        ],
        categories: [{ category: "billing", positive: 2, neutral: 5, negative: 3 }],
        intents: [{ category: "billing", count: 9 }],
        risk_customers: [
          { id: "c1", name: "Ava Hart", company: null, open_tickets: 2, negative_tickets: 3, urgent_open: 1, escalated_open: 0 },
        ],
      },
    },
    "GET /analytics/agents": {
      body: { ai: overview.ai, team: overview.team, agents: overview.agents, agent_names_visible: true },
    },
    "GET /reports/tickets": { body: { columns: ["Ticket", "Rating"], rows: [["TCK-1001", null]], total: 1 } },
    "GET /users": { body: [] },
    ...routes,
  };
  const fetch = vi.fn(async (input: string, init: RequestInit = {}) => {
    const url = new URL(input, "http://localhost");
    const route = all[`${init.method} ${url.pathname.replace("/api/v1", "")}`];
    if (!route) throw new Error(`Unexpected request: ${init.method} ${input}`);
    const reply =
      typeof route === "function" ? route(url, init.body instanceof FormData ? init.body : init.body && JSON.parse(String(init.body))) : route;
    const status = reply.status ?? 200;
    return new Response(status === 204 ? null : JSON.stringify(reply.body), { status, headers: reply.headers });
  });
  vi.stubGlobal("fetch", fetch);
  localStorage.clear();
  return fetch;
}

export function open(path = "/") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App client={createQueryClient()} />
    </MemoryRouter>,
  );
}
