import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import type { KnowledgeDocument, TicketDetail } from "../api/types";
import { agent, manager, open, serve, ticket } from "./server";

const button = (name: string | RegExp) => screen.findByRole("button", { name });
const dialog = async () => within(await screen.findByRole("dialog"));
const citation = { number: 1, title: "Refund policy", heading: "Timing", page: 2, excerpt: "Five days." };
const answered: TicketDetail = {
  ...ticket,
  messages: [
    ...ticket.messages,
    {
      id: "m2",
      created_at: "2026-12-20T10:01:00Z",
      sender: "ai",
      author: "AI assistant",
      body: "It takes five days.",
      sentiment: null,
      citations: [citation],
    },
  ],
};
const doc: KnowledgeDocument = {
  id: "d1",
  title: "Refund policy",
  filename: "refunds.md",
  size_bytes: 2048,
  status: "ready",
  status_reason: null,
  security_state: "unknown",
  created_at: "2026-12-20T10:00:00Z",
  passages: 4,
};

test("a chat message is sent as the customer, and the answer shows its source", async () => {
  let sent: unknown;
  let current = ticket;
  serve({
    "GET /tickets/t1": () => ({ body: current }),
    "POST /tickets/t1/chat": (_, body) => {
      sent = body;
      current = answered;
      return { body: answered };
    },
  });
  open("/chat?ticket=t1");
  await userEvent.type(await screen.findByLabelText("Write as the customer"), "How long?{Enter}");
  expect(await screen.findByText("It takes five days.")).toBeInTheDocument();
  expect(sent).toEqual({ text: "How long?" });
  await userEvent.click(screen.getByText("1 source"));
  expect(screen.getByText("Refund policy › Timing, page 2")).toBeInTheDocument();
  expect(screen.getByLabelText("Write as the customer")).toHaveValue("");
});

test("a message that failed is kept so it can be sent again", async () => {
  serve({ "POST /tickets/t1/chat": { status: 429, body: { error: { message: "Too many AI requests" } } } });
  open("/chat?ticket=t1");
  await userEvent.type(await screen.findByLabelText("Write as the customer"), "How long?{Enter}");
  expect(await screen.findByRole("alert")).toHaveTextContent("Too many AI requests");
  expect(screen.getByLabelText("Write as the customer")).toHaveValue("How long?");
});

test.each([
  [{ status: "escalated" }, /passed to a person/],
  [{ status: "resolved" }, /is resolved/],
  [
    { messages: [{ ...ticket.messages[0], id: "m3", sender: "agent", author: "Alex" }] as TicketDetail["messages"] },
    /A person is handling/,
  ],
])("the chatbot is closed when %o", async (change, text) => {
  serve({ "GET /tickets/t1": { body: { ...ticket, ...change } } });
  open("/chat?ticket=t1");
  expect(await screen.findByText(text)).toBeInTheDocument();
  expect(screen.queryByLabelText("Write as the customer")).not.toBeInTheDocument();
});

test("without a key the chatbot and suggestions are off and say why", async () => {
  serve({ "GET /ai/status": { body: { ready: false } } });
  const first = open("/chat?ticket=t1");
  expect(await screen.findByText("The chatbot is off.")).toBeInTheDocument();
  expect(await button("New chat")).toBeDisabled();
  expect(screen.queryByLabelText("Write as the customer")).not.toBeInTheDocument();
  first.unmount();
  open("/tickets/t1");
  expect(await screen.findByText(/An administrator must add an AI key/)).toBeInTheDocument();
  expect(await button("Suggest a reply")).toBeDisabled();
});

test("a new demo chat uses the invented customer and stays demo data", async () => {
  let sent: unknown;
  serve({
    "POST /tickets": (_, body) => {
      sent = body;
      return { status: 201, body: ticket };
    },
  });
  open("/chat");
  await waitFor(async () => expect(await button("New chat")).toBeEnabled());
  await userEvent.click(await button("New chat"));
  await userEvent.click((await dialog()).getByRole("button", { name: "Start chat" }));
  expect(await screen.findByLabelText("Write as the customer")).toBeInTheDocument();
  expect(sent).toMatchObject({
    dataset: "demo",
    customer_email: "demo.customer@example.com",
    order_reference: "ORD-90001",
  });
});

test("speech is put in the box to check, not sent", async () => {
  class Recognition {
    lang = "";
    onresult: (event: unknown) => void = () => {};
    onend = () => {};
    onerror = () => {};
    abort() {}
    start() {
      this.onresult({ results: [[{ transcript: "where is my parcel" }]] });
      this.onend();
    }
  }
  vi.stubGlobal("SpeechRecognition", Recognition);
  const fetch = serve({});
  open("/chat?ticket=t1");
  await userEvent.click(await button("Speak"));
  expect(screen.getByLabelText("Write as the customer")).toHaveValue("where is my parcel");
  expect(fetch.mock.calls.filter(([, init]) => init?.method === "POST")).toEqual([]);
});

test("a chat can be marked as solved with a rating", async () => {
  let sent: unknown;
  serve({
    "GET /tickets/t1": { body: answered },
    "POST /tickets/t1/chat/end": (_, body) => {
      sent = body;
      return { body: answered };
    },
  });
  open("/chat?ticket=t1");
  await userEvent.click(await button("Solved…"));
  const form = await dialog();
  await userEvent.selectOptions(form.getByLabelText("Rating the customer gives"), "4 of 5");
  await userEvent.click(form.getByRole("button", { name: "Mark as solved" }));
  await waitFor(() => expect(sent).toEqual({ rating: 4 }));
});

test("a suggested category changes nothing until someone uses it", async () => {
  const patches: unknown[] = [];
  serve({
    "POST /tickets/t1/classification": {
      body: { category: "technical", priority: "high", sentiment: "neutral", reason: "The app fails." },
    },
    "PATCH /tickets/t1": (_, body) => {
      patches.push(body);
      return { body: ticket };
    },
  });
  open("/tickets/t1");
  await waitFor(async () => expect(await button(/Suggest category/)).toBeEnabled());
  await userEvent.click(await button(/Suggest category/));
  expect(await screen.findByText("The app fails.")).toBeInTheDocument();
  expect(patches).toEqual([]);
  await userEvent.click(await button("Use these"));
  await waitFor(() => expect(patches).toEqual([{ category: "technical", priority: "high" }]));
});

test("a suggested reply is only put in the box", async () => {
  const fetch = serve({ "POST /tickets/t1/draft": { body: { text: "It takes five days.", citations: [citation] } } });
  open("/tickets/t1");
  await waitFor(async () => expect(await button("Suggest a reply")).toBeEnabled());
  await userEvent.click(await button("Suggest a reply"));
  await waitFor(() => expect(screen.getByLabelText("Add a reply")).toHaveValue("It takes five days."));
  expect(screen.getByText(/Written by AI. Check it/)).toBeInTheDocument();
  expect(fetch.mock.calls.some(([url]) => url.includes("/replies"))).toBe(false);
});

test("documents show their problems and whether they were checked", async () => {
  serve({
    "GET /knowledge/documents": {
      body: [
        doc,
        { ...doc, id: "d2", title: "Scan", status: "failed", status_reason: "No text was found", passages: 0 },
        { ...doc, id: "d3", title: "Trap", status: "blocked", security_state: "blocked", status_reason: "Hidden", passages: 0 },
      ],
    },
  });
  open("/knowledge");
  expect(await screen.findByText("Not fully checked")).toBeInTheDocument();
  expect(screen.getByText("No text was found")).toBeInTheDocument();
  expect(screen.getByText("Attack found")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Read Trap" })).not.toBeInTheDocument();
});

test("a document is uploaded to the data being shown", async () => {
  let sent: FormData | undefined;
  const fetch = serve({
    "POST /knowledge/documents": (_, body) => {
      sent = body as FormData;
      return { status: 202, body: doc };
    },
  });
  open("/knowledge");
  await userEvent.click(await button("Add document"));
  const form = await dialog();
  // jsdom does not see files chosen in a test, so the "required" check has to be off.
  const file = form.getByLabelText<HTMLInputElement>(/PDF, TXT or MD/);
  expect(file).toBeRequired();
  file.required = false;
  await userEvent.click(form.getByRole("button", { name: "Add document" }));
  await waitFor(() => expect(sent?.get("dataset")).toBe("demo"));
  const headers = new Headers(fetch.mock.calls.find(([, init]) => init?.method === "POST")?.[1]?.headers);
  expect(headers.get("Content-Type")).toBeNull();
  expect(headers.get("X-SupportIQ-Request")).toBe("1");
});

test("agents can search and read documents but not change them", async () => {
  serve({
    "GET /auth/me": { body: agent },
    "GET /knowledge/documents": { body: [doc] },
    "GET /knowledge/search": (url) => ({
      body: url.searchParams.get("q") === "refund time" ? [{ ...citation, similarity: 0.61 }] : [],
    }),
  });
  open("/knowledge");
  expect(await button("Read Refund policy")).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Delete|Add document/ })).not.toBeInTheDocument();
  await userEvent.type(screen.getByRole("searchbox"), "refund time{Enter}");
  expect(await screen.findByText("61% similar")).toBeInTheDocument();
  await userEvent.clear(screen.getByRole("searchbox"));
  await userEvent.type(screen.getByRole("searchbox"), "bread{Enter}");
  expect(await screen.findByText(/would pass this question to a person/)).toBeInTheDocument();
});

test("AI quality that was not measured is not given a number", async () => {
  const base = { model: "m", sample_count: 0, created_at: "2026-12-21T10:00:00Z", status_reason: null, scores: null };
  serve({
    "GET /auth/me": { body: manager },
    "GET /system/status": {
      body: {
        operations_mode: "demo",
        ai_configured: false,
        chat_model: "c",
        security_model: "s",
        reviewer_refund_limit: "100.00",
        max_refund_amount: "5000.00",
      },
    },
    "GET /ai/evaluations": {
      body: [
        { ...base, kind: "retrieval", status: "completed", sample_count: 28, scores: { right_passage_first: 85 } },
        { ...base, kind: "classification", status: "not_run", status_reason: "No AI key is configured" },
      ],
    },
  });
  open("/settings/system");
  expect(await screen.findByText("85%")).toBeInTheDocument();
  expect(screen.getByText("Not measured: No AI key is configured.")).toBeInTheDocument();
});
