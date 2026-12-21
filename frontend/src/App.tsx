import { MutationCache, QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { type ComponentType, lazy } from "react";
import { Link, Route, Routes } from "react-router";
import { ApiError } from "./api/client";
import { SessionProvider, useSession } from "./auth/session";
import { Layout } from "./components/Layout";
import { ErrorState } from "./components/ui";
import { PAGES } from "./navigation";
import { ComingSoon } from "./pages/ComingSoon";
import { SignInPage } from "./pages/SignInPage";

// Each page is loaded when first opened, so signing in does not wait for the charts.
const page = <K extends string>(load: () => Promise<Record<K, ComponentType>>, name: K) =>
  lazy(async () => ({ default: (await load())[name] }));

const OverviewPage = page(() => import("./pages/overview/OverviewPage"), "OverviewPage");
const TicketsPage = page(() => import("./pages/tickets/TicketsPage"), "TicketsPage");
const ApprovalsPage = page(() => import("./pages/tickets/ApprovalsPage"), "ApprovalsPage");
const TicketPage = page(() => import("./pages/tickets/TicketPage"), "TicketPage");
const ChatPage = page(() => import("./pages/ChatPage"), "ChatPage");
const SentimentPage = page(() => import("./pages/SentimentPage"), "SentimentPage");
const AgentsPage = page(() => import("./pages/AgentsPage"), "AgentsPage");
const ReportsPage = page(() => import("./pages/ReportsPage"), "ReportsPage");
const SettingsPage = page(() => import("./pages/settings/SettingsPage"), "SettingsPage");

export function createQueryClient() {
  // An expired session anywhere returns the user to the sign-in page.
  const onError = (error: Error) => {
    if (error instanceof ApiError && error.status === 401) client.setQueryData(["me"], null);
  };
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({ onError }),
    mutationCache: new MutationCache({ onError }),
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        // Retry only when the server could not be reached or failed, never a refusal.
        retry: (attempts, error) =>
          attempts < 1 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
      },
    },
  });
  return client;
}

function Pages() {
  const { user } = useSession();
  if (!user) return <SignInPage />;
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<OverviewPage />} />
        <Route path="/tickets" element={<TicketsPage />} />
        <Route path="/tickets/approvals" element={<ApprovalsPage />} />
        <Route path="/tickets/:id" element={<TicketPage />} />
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/sentiment" element={<SentimentPage />} />
        <Route path="/agents" element={<AgentsPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/settings/:tab?" element={<SettingsPage />} />
        {PAGES.map(
          (page) =>
            page.planned && (
              <Route key={page.path} path={page.path} element={<ComingSoon features={page.planned} />} />
            ),
        )}
        <Route
          path="*"
          element={
            <p className="text-ink-2">
              There is nothing at this address.{" "}
              <Link to="/" className="text-accent-soft underline">
                Go to the overview
              </Link>
            </p>
          }
        />
      </Route>
    </Routes>
  );
}

export function App({ client }: { client: QueryClient }) {
  return (
    <QueryClientProvider client={client}>
      <SessionProvider
        fallback={(error, retry) => (
          <div className="grid min-h-dvh place-items-center">
            {error ? (
              <ErrorState error={error} retry={retry} />
            ) : (
              <p role="status" className="text-ink-3 text-sm">
                Loading…
              </p>
            )}
          </div>
        )}
      >
        <Pages />
      </SessionProvider>
    </QueryClientProvider>
  );
}
