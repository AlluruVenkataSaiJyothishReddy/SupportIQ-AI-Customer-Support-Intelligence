import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy } from "react";
import { Link, Route, Routes } from "react-router";
import { ApiError } from "./api/client";
import { SessionProvider, useSession } from "./auth/session";
import { Layout } from "./components/Layout";
import { ErrorState } from "./components/ui";
import { PAGES } from "./navigation";
import { ComingSoon } from "./pages/ComingSoon";
import { SignInPage } from "./pages/SignInPage";

// Loaded separately: the charts are most of the download, and sign-in does not need them.
const OverviewPage = lazy(() =>
  import("./pages/overview/OverviewPage").then((module) => ({ default: module.OverviewPage })),
);

export function createQueryClient() {
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      // An expired session anywhere returns the user to the sign-in page.
      onError: (error) => {
        if (error instanceof ApiError && error.status === 401) client.setQueryData(["me"], null);
      },
    }),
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
