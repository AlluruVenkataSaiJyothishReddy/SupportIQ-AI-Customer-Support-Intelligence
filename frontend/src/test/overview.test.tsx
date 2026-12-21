import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { healthLevel } from "../charts/HealthGauge";
import { bucketLabel, duration, percent } from "../format";
import { PAGES } from "../navigation";
import { open, overview, serve } from "./server";

const card = (name: string) => screen.findByRole("region", { name });

test("shows the figures the server sent", async () => {
  serve({});
  open();
  const metrics = within(await card("Key metrics"));
  for (const value of ["75%", "40%", "1.2h", "17"]) {
    expect(metrics.getByText(value)).toBeInTheDocument();
  }
  expect(screen.getByRole("meter")).toHaveAttribute("aria-valuetext", "779 of 1000, Good");
  expect(screen.getByText("5 of 17 open")).toBeInTheDocument();
  expect(await screen.findByText("TCK-1001")).toBeInTheDocument();
  expect(screen.getByText("Waiting")).toBeInTheDocument();
});

test("a slower reply is marked worse and a quicker one better", async () => {
  serve({});
  open();
  const metrics = within(await card("Key metrics"));
  expect(metrics.getByText(/12m \(better\)/)).toBeInTheDocument(); // reply time fell
  expect(metrics.getByText(/3 points \(worse\)/)).toBeInTheDocument(); // satisfaction fell
});

test("demo data is clearly labelled, and live data is not", async () => {
  serve({
    "GET /analytics/overview": (url) => ({
      body: { ...overview, dataset: url.searchParams.get("dataset") ?? "demo" },
    }),
  });
  open();
  expect(await screen.findByText(/is invented/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Live data" }));
  await waitFor(() => expect(screen.queryByText(/is invented/)).not.toBeInTheDocument());
});

test("choosing a period asks the server for it", async () => {
  const fetch = serve({});
  open();
  await userEvent.click(await screen.findByRole("button", { name: "30 days" }));
  await waitFor(() =>
    expect(fetch.mock.calls.some(([url]) => url.includes("overview?range=30d"))).toBe(true),
  );
  expect(screen.getByRole("button", { name: "30 days" })).toHaveAttribute("aria-pressed", "true");
});

test("charts can be read as tables", async () => {
  serve({});
  open();
  await userEvent.click(
    await screen.findByRole("button", { name: /conversations over time: show as table/ }),
  );
  const table = within(await card("AI-managed conversations over time")).getByRole("table");
  expect(within(table).getByRole("row", { name: "November 2026 42 49" })).toBeInTheDocument();
});

test("missing figures are shown as missing, never as zero", async () => {
  const none = { value: null, change: null, sample: 0 };
  serve({
    "GET /analytics/overview": {
      body: {
        ...overview,
        satisfaction: none,
        ai_resolution: none,
        first_reply_minutes: none,
        health: { ...overview.health, score: null },
        conversations: [{ start: "2026-12-01", ai: 0, human: 0 }],
        categories: [{ category: "billing", count: 0 }],
        ai: { ...overview.ai, handled: 0 },
        team: { ...overview.team, handled: 0 },
      },
    },
    "GET /tickets": { body: { dataset: "live", total: 0, items: [] } },
  });
  open();
  const metrics = within(await card("Key metrics"));
  expect(metrics.getAllByText("–")).toHaveLength(3);
  expect(metrics.queryByText("0%")).not.toBeInTheDocument();
  expect(screen.getByRole("meter")).toHaveAttribute("aria-valuetext", "Not enough data");
  expect(screen.getByText("No conversations in this period.")).toBeInTheDocument();
  expect(await screen.findByText("No tickets yet.")).toBeInTheDocument();
});

test("a server error can be retried", async () => {
  let broken = true;
  serve({
    "GET /analytics/overview": () =>
      broken ? { status: 422, body: { error: { message: "Something is wrong" } } } : { body: overview },
  });
  open();
  expect(await screen.findByRole("alert")).toHaveTextContent("Something is wrong");
  broken = false;
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await card("Key metrics")).toBeInTheDocument();
});

test("every page in the menu opens, and unfinished ones say so", async () => {
  serve({});
  open();
  for (const page of PAGES) {
    const menu = await screen.findAllByRole("link", { name: page.title });
    await userEvent.click(menu[0] as HTMLElement);
    expect(await screen.findByRole("heading", { level: 1, name: page.title })).toBeInTheDocument();
    if (page.planned) expect(screen.getByText("Not built yet")).toBeInTheDocument();
  }
});

test("formatting", () => {
  expect([null, 0.5, 5.25, 90, 2880].map(duration)).toEqual(["–", "30s", "5.3m", "1.5h", "2d"]);
  expect([null, 0, 66.7].map(percent)).toEqual(["–", "0%", "67%"]);
  expect(bucketLabel("2026-12-01", "month", true)).toBe("December 2026");
  expect(bucketLabel("2026-12-21", "week", true)).toBe("Week of 21 Dec 2026");
  expect([700, 699, 499].map((s) => healthLevel(s).label)).toEqual([
    "Good",
    "Needs attention",
    "At risk",
  ]);
});
