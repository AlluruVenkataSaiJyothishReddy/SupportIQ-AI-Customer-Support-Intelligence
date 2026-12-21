import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { manager, open, serve } from "./server";

const signedOut = { status: 401, body: { error: { code: "x", message: "Sign in to continue" } } };

async function fillIn() {
  await userEvent.type(await screen.findByLabelText("Email"), "manager@example.com");
  await userEvent.type(screen.getByLabelText("Password"), "secret-password");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
}

test("signs in, and keeps nothing secret in browser storage", async () => {
  const fetch = serve({
    "GET /auth/me": signedOut,
    "POST /auth/session": (_, body) => {
      expect(body).toEqual({ email: "manager@example.com", password: "secret-password" });
      return { body: manager };
    },
  });
  open();
  await fillIn();
  expect(await screen.findByText("Morgan Manager")).toBeInTheDocument();
  expect(localStorage.length + sessionStorage.length).toBe(0);
  for (const [, init] of fetch.mock.calls) {
    expect(new Headers(init?.headers).get("X-SupportIQ-Request")).toBe("1");
  }
});

test("shows why sign-in failed and lets you try again", async () => {
  serve({
    "GET /auth/me": signedOut,
    "POST /auth/session": { status: 401, body: { error: { message: "Incorrect email or password" } } },
  });
  open();
  await fillIn();
  expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect email or password");
  expect(screen.getByRole("button", { name: "Sign in" })).toBeEnabled();
});

test("signing up asks for an account, and does not pretend you are in", async () => {
  const sent: unknown[] = [];
  serve({
    "GET /auth/me": signedOut,
    "POST /auth/sign-up": (_, body) => {
      sent.push(body);
      return { status: 202, body: null };
    },
  });
  open();
  await userEvent.click(await screen.findByRole("button", { name: "Create an account" }));
  await userEvent.type(screen.getByLabelText("Name"), "Sam Lee");
  await userEvent.type(screen.getByLabelText("Email"), "sam@example.com");
  await userEvent.type(screen.getByLabelText(/^Password, at least/), "a long password 1");
  await userEvent.type(screen.getByLabelText("Password again"), "a long password 2");
  await userEvent.click(screen.getByRole("button", { name: "Create account" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("do not match");
  expect(sent).toEqual([]);
  await userEvent.clear(screen.getByLabelText("Password again"));
  await userEvent.type(screen.getByLabelText("Password again"), "a long password 1");
  await userEvent.click(screen.getByRole("button", { name: "Create account" }));
  expect(await screen.findByRole("heading", { name: "Request received" })).toBeInTheDocument();
  expect(sent).toEqual([{ full_name: "Sam Lee", email: "sam@example.com", password: "a long password 1" }]);
  await userEvent.click(screen.getByRole("button", { name: "Back to sign in" }));
  expect(screen.getByRole("heading", { name: "Sign in to SupportIQ" })).toBeInTheDocument();
});

test("a password can be shown and hidden, without submitting the form", async () => {
  const fetch = serve({ "GET /auth/me": signedOut });
  open();
  const field = await screen.findByLabelText("Password");
  await userEvent.type(field, "secret");
  expect(field).toHaveAttribute("type", "password");
  await userEvent.click(screen.getByRole("button", { name: "Show password" }));
  expect(field).toHaveAttribute("type", "text");
  expect(field).toHaveValue("secret");
  await userEvent.click(screen.getByRole("button", { name: "Hide password" }));
  expect(field).toHaveAttribute("type", "password");
  expect(fetch.mock.calls.filter(([, init]) => init?.method === "POST")).toEqual([]);
});

test("signing out returns to the sign-in page", async () => {
  serve({ "DELETE /auth/session": { status: 204 } });
  open();
  await userEvent.click(await screen.findByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("heading", { name: "Sign in to SupportIQ" })).toBeInTheDocument();
});

test("a failed sign-out says so instead of pretending", async () => {
  serve({ "DELETE /auth/session": { status: 500, body: null } });
  open();
  await userEvent.click(await screen.findByRole("button", { name: "Sign out" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("still signed in");
  expect(screen.getByText("Morgan Manager")).toBeInTheDocument();
});

test("a session that expires mid-use goes back to sign-in", async () => {
  serve({ "GET /analytics/overview": signedOut });
  open();
  expect(await screen.findByRole("heading", { name: "Sign in to SupportIQ" })).toBeInTheDocument();
});

test("an unreachable server is reported, not shown as signed out", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
  open();
  await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Cannot reach the server"), {
    timeout: 3000,
  });
  expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
});
