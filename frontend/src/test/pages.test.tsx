import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { agent, approval, approvalFigures, manager, open, row, serve, ticket } from "./server";

const button = (name: string | RegExp) => screen.findByRole("button", { name });
const card = (name: string) => screen.findByRole("region", { name });
const dialog = async () => within(await screen.findByRole("dialog"));
const calls = (fetch: ReturnType<typeof serve>, start: string) =>
  fetch.mock.calls.map(([url, init]) => `${init?.method} ${url.replace("/api/v1", "")}`).filter((c) => c.startsWith(start));

// --- Demo and live data ---

test("the choice of data is remembered, and filters do not follow it", async () => {
  const fetch = serve({});
  open("/tickets?search=ava&page=2");
  await userEvent.click(await button("Live data"));
  await waitFor(() => expect(calls(fetch, "GET /tickets?").at(-1)).toBe("GET /tickets?dataset=live&limit=25&offset=0"));
  expect(localStorage.getItem("supportiq-dataset")).toBe("live");
});

test("figures from one kind of data never appear under the other's label", async () => {
  serve({
    "GET /tickets": (url) =>
      url.searchParams.get("dataset") === "demo"
        ? { body: { total: 1, items: [ticket] } }
        : { status: 422, body: { error: { message: "Broken" } } },
  });
  open("/tickets");
  expect(await screen.findByText("TCK-1001")).toBeInTheDocument();
  await userEvent.click(await button("Live data"));
  expect(screen.queryByText("TCK-1001")).not.toBeInTheDocument();
  expect(await screen.findByRole("alert")).toHaveTextContent("Broken");
});

// --- Tickets ---

test("filters are sent to the server", async () => {
  const fetch = serve({});
  open("/tickets");
  await userEvent.type(await screen.findByRole("searchbox"), "ORD-1001{Enter}");
  await userEvent.selectOptions(await screen.findByLabelText("Status"), "Not resolved");
  await userEvent.selectOptions(screen.getByLabelText("Priority"), "Urgent");
  await userEvent.click(screen.getByLabelText("Assigned to me"));
  await waitFor(() =>
    expect(calls(fetch, "GET /tickets?").at(-1)).toBe(
      "GET /tickets?dataset=demo&search=ORD-1001&unresolved=true&priority=urgent&assignee_id=u1&limit=25&offset=0",
    ),
  );
});

test("a new ticket is live data, and opens", async () => {
  let sent: unknown;
  serve({
    "POST /tickets": (_, body) => {
      sent = body;
      return { status: 201, body: { ...ticket, is_demo: false } };
    },
    "GET /tickets/t1": { body: { ...ticket, is_demo: false } },
  });
  open("/tickets");
  await userEvent.click(await button("New ticket"));
  const form = await dialog();
  await userEvent.type(form.getByLabelText("Customer name"), "Ava Hart");
  await userEvent.type(form.getByLabelText("Customer email"), "ava@example.com");
  await userEvent.type(form.getByLabelText("Subject"), "Charged twice");
  await userEvent.type(form.getByLabelText("What happened"), "Two payments");
  await userEvent.click(form.getByRole("button", { name: "Create ticket" }));
  expect(await screen.findByRole("heading", { level: 2, name: ticket.subject })).toBeInTheDocument();
  expect(sent).toMatchObject({ customer_name: "Ava Hart", order_reference: null, category: "other", priority: "medium" });
  expect(localStorage.getItem("supportiq-dataset")).toBe("live");
  expect(screen.queryByText(/Demo ticket/)).not.toBeInTheDocument();
});

test("a ticket labels itself as demo, and a reply says it is not sent", async () => {
  const fetch = serve({ "POST /tickets/t1/replies": { body: ticket } });
  open("/tickets/t1");
  expect(await screen.findByText(/Demo ticket: invented/)).toBeInTheDocument();
  expect(screen.getByText(/the customer does not receive it/)).toBeInTheDocument();
  await userEvent.type(screen.getByLabelText("Add a reply"), "On it");
  await userEvent.click(await button("Save reply"));
  await waitFor(() => expect(calls(fetch, "POST")).toEqual(["POST /tickets/t1/replies"]));
  await waitFor(() => expect(screen.getByLabelText("Add a reply")).toHaveValue(""));
});

test("a refused change is explained and the real value stays", async () => {
  serve({
    "PATCH /tickets/t1": { status: 409, body: { error: { message: "A request is still waiting" } } },
  });
  open("/tickets/t1");
  await userEvent.selectOptions(await screen.findByLabelText("Status"), "Resolved");
  expect(await screen.findByRole("alert")).toHaveTextContent("A request is still waiting");
  expect(screen.getByLabelText("Status")).toHaveValue("waiting_on_customer");
});

test("a reply that was not saved is not thrown away", async () => {
  serve({ "POST /tickets/t1/replies": { status: 500, body: null } });
  open("/tickets/t1");
  await userEvent.type(await screen.findByLabelText("Add a reply"), "Long answer");
  await userEvent.click(await button("Save reply"));
  expect(await screen.findByRole("alert")).toBeInTheDocument();
  expect(screen.getByLabelText("Add a reply")).toHaveValue("Long answer");
});

test("agents take tickets, managers hand them out, and others only read", async () => {
  const sent: unknown[] = [];
  const patch = (_: URL, body: unknown) => {
    sent.push(body);
    return { body: ticket };
  };
  serve({ "GET /auth/me": { body: agent }, "PATCH /tickets/t1": patch });
  const first = open("/tickets/t1");
  await userEvent.click(await button("Assign to me"));
  await waitFor(() => expect(sent).toEqual([{ assignee_id: "u2" }]));
  first.unmount();

  serve({ "PATCH /tickets/t1": patch });
  const second = open("/tickets/t1");
  await screen.findByRole("option", { name: "Alex Agent" });
  await userEvent.selectOptions(screen.getByLabelText("Assigned to"), "Alex Agent");
  await waitFor(() => expect(sent).toHaveLength(2));
  second.unmount();

  serve({ "GET /auth/me": { body: { ...agent, permissions: ["tickets.read"] } } });
  open("/tickets/t1");
  expect(await screen.findByLabelText("Status")).toBeDisabled();
  expect(screen.queryByLabelText("Add a reply")).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Escalate|Request/ })).not.toBeInTheDocument();
});

// --- Refunds and cancellations ---

test("a refund is only asked for, never done, from a ticket", async () => {
  let sent: unknown;
  serve({
    "POST /approvals": (_, body) => {
      sent = body;
      return { status: 201, body: approval };
    },
  });
  open("/tickets/t1");
  await userEvent.click(await button("Request refund"));
  const form = await dialog();
  expect(form.getByText(/until someone else approves/)).toBeInTheDocument();
  await userEvent.type(form.getByLabelText(/Amount/), "50");
  await userEvent.type(form.getByLabelText("Reason"), "charged twice");
  await userEvent.click(form.getByRole("button", { name: "Send for approval" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  expect(sent).toEqual({
    ticket_id: "t1",
    request: { action: "refund", order_reference: "ORD-1001", amount: "50", reason: "charged twice" },
  });
});

test("approving says it is a simulation, before and after", async () => {
  let done = false;
  serve({
    "GET /approvals": () => ({
      body: [
        done
          ? {
              ...approval,
              status: "approved",
              cannot_decide: "This request is approved",
              operation: { id: "o1", mode: "demo", status: "simulated", provider_reference: "x", detail: "" },
            }
          : approval,
      ],
    }),
    "POST /approvals/a1/decision": (_, body) => {
      expect(body).toEqual({ decision: "approve", note: null });
      done = true;
      return { body: approval };
    },
  });
  open("/tickets/approvals");
  expect(await screen.findByText("Refund $50.00 on ORD-1001")).toBeInTheDocument();
  await userEvent.click(await button("Approve…"));
  const form = await dialog();
  expect(form.getByText(/no money can move/)).toBeInTheDocument();
  await userEvent.click(form.getByRole("button", { name: "Approve" }));
  expect(await screen.findByText(/This was a simulation. No order was changed/)).toBeInTheDocument();
});

test("a refused approval stays open and says why", async () => {
  serve({
    "GET /approvals": { body: [approval] },
    "POST /approvals/a1/decision": { status: 409, body: { error: { message: "Already decided" } } },
  });
  open("/tickets/approvals");
  await userEvent.click(await button("Approve…"));
  await userEvent.click((await dialog()).getByRole("button", { name: "Approve" }));
  expect(await (await dialog()).findByRole("alert")).toHaveTextContent("Already decided");
});

test("someone who may not decide sees the reason instead of buttons", async () => {
  serve({ "GET /approvals": { body: [{ ...approval, cannot_decide: "You cannot decide your own request" }] } });
  open("/tickets/approvals");
  expect(await screen.findByText("You cannot decide your own request.")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Approve|Reject/ })).not.toBeInTheDocument();
});

test.each([
  ["unknown", "sandbox", /may or may not have happened/],
  ["confirmed", "sandbox", /No real money moved/],
  ["failed", "sandbox", /did not do this/],
  ["pending", "sandbox", /no result has been recorded/],
])("an operation that is %s is described truthfully", async (status, mode, text) => {
  const operation = { id: "o1", mode, status, provider_reference: null, detail: null };
  serve({ "GET /approvals": { body: [{ ...approval, status: "approved", operation }] } });
  open("/tickets/approvals?show=all");
  expect(await screen.findByText(text)).toBeInTheDocument();
  const unsettled = ["unknown", "pending"].includes(status);
  expect(screen.queryAllByRole("button", { name: "Ask the provider" })).toHaveLength(unsettled ? 1 : 0);
});

test("approval figures label simulated refunds and never add them to real ones", async () => {
  serve({
    "GET /approvals/figures": {
      body: {
        ...approvalFigures,
        waiting: 3,
        waiting_for_you: 2,
        unsettled: 1,
        requested: 9,
        requested_by_ai: 4,
        approved: 3,
        rejected: 1,
        expired: 2,
        median_decision_minutes: 12,
        refunds: [
          { mode: "demo", currency: "USD", count: 2, amount: "70.00" },
          { mode: "production", currency: "USD", count: 1, amount: "5.00" },
        ],
      },
    },
  });
  open("/tickets/approvals");
  const figures = within(await card("Results of all requests"));
  expect(await figures.findByText("75%")).toBeInTheDocument(); // 3 of 4 decided
  expect(figures.getByText("Refunded, simulated").parentElement).toHaveTextContent("$70.002 refunds, no money moved");
  expect(figures.getByText("Refunded").parentElement).toHaveTextContent("$5.001 refund, confirmed by the provider");
  expect(figures.getByText(/1 approved request has no clear result/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: /Tickets & Cases.*2 waiting for your decision/ })).toBeInTheDocument();
});

test("people who cannot decide are not asked to, and see their own figures", async () => {
  const fetch = serve({ "GET /auth/me": { body: agent } });
  const first = open("/tickets");
  await screen.findByRole("link", { name: "Approvals" });
  expect(calls(fetch, "GET /approvals/figures")).toEqual([]);
  first.unmount();
  open("/tickets/approvals");
  expect(await screen.findByText("No requests were made in this period.")).toBeInTheDocument();
  expect(screen.getByRole("heading", { name: "Results of your requests" })).toBeInTheDocument();
});

// --- Other pages ---

test("sentiment shares leave out tickets that were not assessed", async () => {
  serve({});
  open("/sentiment");
  const metrics = within(await card("Key metrics"));
  expect(metrics.getByText("20%")).toBeInTheDocument(); // 2 of 10
  expect(metrics.getByText("30%")).toBeInTheDocument(); // 3 of 10
  expect(screen.getByText(/not counted as neutral/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Ava Hart" })).toHaveAttribute("href", "/tickets?search=Ava%20Hart");
});

test("results for each agent are shown only when the server allows it", async () => {
  serve({});
  const first = open("/agents");
  expect(await screen.findAllByText("Priya Raman")).not.toHaveLength(0);
  first.unmount();
  const all = { ...row, name: "All agents" };
  serve({ "GET /analytics/agents": { body: { ai: all, team: all, agents: [], agent_names_visible: false } } });
  open("/agents");
  expect(await screen.findByText(/Only managers and admins can see/)).toBeInTheDocument();
});

test("a report is downloaded, and a failed or cut-off download says so", async () => {
  let reply: { status?: number; body?: unknown; headers?: Record<string, string> } = {
    headers: { "Content-Disposition": 'attachment; filename="x.csv"', "X-Truncated": "true" },
  };
  serve({
    "GET /reports/tickets": (url) =>
      url.searchParams.get("format") === "csv"
        ? reply
        : { body: { columns: ["Ticket", "Rating"], rows: [["TCK-1001", null]], total: 1 } },
  });
  URL.createObjectURL = vi.fn(() => "blob:x");
  URL.revokeObjectURL = vi.fn();
  let saved = "";
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
    saved = this.download;
  });
  open("/reports");
  expect(await screen.findByRole("row", { name: "TCK-1001 –" })).toBeInTheDocument();
  await userEvent.click(await button("Download CSV"));
  expect(await screen.findByRole("alert")).toHaveTextContent("newest 10,000 rows");
  expect(saved).toBe("x.csv");

  saved = "";
  reply = { status: 403, body: { error: { message: "Not allowed" } } };
  await userEvent.click(await button("Download CSV"));
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Not downloaded. Not allowed"));
  expect(saved).toBe("");
});

test("agents cannot open reports or admin settings", async () => {
  const fetch = serve({ "GET /auth/me": { body: agent } });
  const first = open("/reports");
  expect(await screen.findByText(/Only managers and admins can open reports/)).toBeInTheDocument();
  expect(calls(fetch, "GET /reports")).toEqual([]);
  first.unmount();
  open("/settings/users");
  expect(await screen.findByText(/nothing here that your role can open/)).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Audit log" })).not.toBeInTheDocument();
});

test("passwords must match, and a wrong current password is reported", async () => {
  const fetch = serve({
    "POST /auth/password": { status: 403, body: { error: { message: "Current password is incorrect" } } },
  });
  open("/settings");
  await userEvent.type(await screen.findByLabelText("Current password"), "old");
  await userEvent.type(screen.getByLabelText(/New password, at least/), "a long password 1");
  await userEvent.type(screen.getByLabelText("New password again"), "a long password 2");
  await userEvent.click(await button("Change password"));
  expect(await screen.findByRole("alert")).toHaveTextContent("do not match");
  expect(calls(fetch, "POST")).toEqual([]);
  await userEvent.clear(screen.getByLabelText("New password again"));
  await userEvent.type(screen.getByLabelText("New password again"), "a long password 1");
  await userEvent.click(await button("Change password"));
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Current password is incorrect"));
});

test("admins manage others but not themselves", async () => {
  const admin = { ...manager, permissions: ["users.manage"] };
  const other = { id: "u9", email: "sam@example.com", full_name: "Sam", roles: ["agent"], is_active: true, awaiting_approval: false, is_demo: false };
  const sent: unknown[] = [];
  serve({
    "GET /auth/me": { body: admin },
    "GET /users": { body: [{ ...other, id: "u1", full_name: "Morgan Manager" }, other] },
    "PATCH /users/u9": (_, body) => {
      sent.push(body);
      return { body: other };
    },
  });
  open("/settings/users");
  await userEvent.selectOptions(await screen.findByLabelText("Role of Sam"), "Reviewer");
  expect(screen.queryByLabelText("Role of Morgan Manager")).not.toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole("button", { name: "Deactivate Sam" })).toBeEnabled());
  await userEvent.click(await button("Deactivate Sam"));
  await userEvent.click((await dialog()).getByRole("button", { name: "Deactivate" }));
  await waitFor(() => expect(sent).toEqual([{ role: "reviewer" }, { is_active: false }]));
});

test("an admin approves a sign-up with a role, and can decline one", async () => {
  const admin = { ...manager, permissions: ["users.manage"] };
  const person = { id: "u9", email: "sam@example.com", full_name: "Sam", roles: ["agent"], is_active: false, awaiting_approval: true, is_demo: false, created_at: "2026-12-21T10:00:00Z" };
  const sent: unknown[] = [];
  serve({
    "GET /auth/me": { body: admin },
    "GET /users": { body: [person, { ...person, id: "u8", full_name: "Kim" }] },
    "PATCH /users/u9": (_, body) => {
      sent.push(body);
      return { body: person };
    },
    "DELETE /users/u8": () => {
      sent.push("declined");
      return { status: 204 };
    },
  });
  open("/settings/users");
  expect(await screen.findByRole("link", { name: "Settings 2 waiting for an account" })).toBeInTheDocument();
  expect(screen.queryByLabelText("Role of Sam")).not.toBeInTheDocument(); // not among the real accounts
  await userEvent.click(await button("Approve Sam…"));
  await userEvent.selectOptions((await dialog()).getByLabelText("Role"), "Reviewer");
  await userEvent.click((await dialog()).getByRole("button", { name: "Approve" }));
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  await userEvent.click(await button("Decline Kim…"));
  await userEvent.click((await dialog()).getByRole("button", { name: "Decline" }));
  await waitFor(() => expect(sent).toEqual([{ role: "reviewer", is_active: true }, "declined"]));
});

test("a session that ends while saving goes back to sign-in", async () => {
  serve({ "POST /tickets/t1/replies": { status: 401, body: { error: { message: "Sign in to continue" } } } });
  open("/tickets/t1");
  await userEvent.type(await screen.findByLabelText("Add a reply"), "hello");
  await userEvent.click(await button("Save reply"));
  expect(await screen.findByRole("heading", { name: "Sign in to SupportIQ" })).toBeInTheDocument();
});
