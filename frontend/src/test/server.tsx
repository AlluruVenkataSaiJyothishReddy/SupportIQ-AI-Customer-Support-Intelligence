import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import { App, createQueryClient } from "../App";
import type { Overview, Ticket, User } from "../api/types";

export const manager: User = {
  id: "u1",
  email: "manager@example.com",
  full_name: "Morgan Manager",
  roles: ["manager"],
  permissions: [],
  is_demo: false,
};

const row = { handled: 10, resolution_rate: 90, first_reply_minutes: 56, satisfaction: 80 };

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

export const ticket: Ticket = {
  id: "t1",
  reference: "TCK-1001",
  created_at: "2026-12-20T10:00:00Z",
  subject: "Charged twice this month",
  customer: { id: "c1", name: "Ava Hart", company: null },
  category: "billing",
  priority: "urgent",
  status: "waiting_on_customer",
  ai_involvement: "assisted",
  is_demo: true,
};

type Reply = { status?: number; body?: unknown };

/** Fake API. Keys look like "GET /auth/me"; a function receives the request's URL and body. */
export function serve(routes: Record<string, Reply | ((url: URL, body: unknown) => Reply)>) {
  const all: typeof routes = {
    "GET /auth/me": { body: manager },
    "GET /analytics/overview": { body: overview },
    "GET /tickets": { body: { dataset: "demo", total: 1, items: [ticket] } },
    ...routes,
  };
  const fetch = vi.fn(async (input: string, init: RequestInit = {}) => {
    const url = new URL(input, "http://localhost");
    const route = all[`${init.method} ${url.pathname.replace("/api/v1", "")}`];
    if (!route) throw new Error(`Unexpected request: ${init.method} ${input}`);
    const reply =
      typeof route === "function" ? route(url, init.body && JSON.parse(String(init.body))) : route;
    const status = reply.status ?? 200;
    return new Response(status === 204 ? null : JSON.stringify(reply.body), { status });
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

export function open(path = "/") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App client={createQueryClient()} />
    </MemoryRouter>,
  );
}
