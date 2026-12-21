import { useQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, createContext, useContext, useEffect } from "react";
import { ApiError, api } from "../api/client";
import type { User } from "../api/types";

const RENEW_EVERY_MS = 10 * 60 * 1000;

interface Session {
  user: User | null;
  can: (permission: string) => boolean;
  signIn: (email: string, password: string) => Promise<void>;
  signOut: () => Promise<void>;
}

const SessionContext = createContext<Session | null>(null);

export function SessionProvider({
  children,
  fallback,
}: {
  children: ReactNode;
  fallback: (error: Error | null, retry: () => void) => ReactNode;
}) {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      try {
        return await api<User>("/auth/me");
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }
    },
    staleTime: Number.POSITIVE_INFINITY,
  });
  const user = query.data ?? null;

  useEffect(() => {
    if (!user) return;
    const timer = setInterval(() => {
      // Leave the session to run out while the tab is in the background.
      if (document.visibilityState !== "visible") return;
      api("/auth/session/renew", { method: "POST" }).catch((error) => {
        if (error instanceof ApiError && error.status === 401) client.setQueryData(["me"], null);
      });
    }, RENEW_EVERY_MS);
    return () => clearInterval(timer);
  }, [user, client]);

  if (query.data === undefined) return fallback(query.error, () => void query.refetch());

  // Whoever signs in next must not see data cached for the previous person.
  const switchTo = (next: User | null) => {
    client.removeQueries({ predicate: (q) => q.queryKey[0] !== "me" });
    client.setQueryData(["me"], next);
  };
  const session: Session = {
    user,
    // For deciding what to show. The server checks every request itself.
    can: (permission) => user?.permissions.includes(permission) ?? false,
    signIn: async (email, password) => {
      switchTo(await api<User>("/auth/session", { method: "POST", body: { email, password } }));
    },
    signOut: async () => {
      try {
        await api("/auth/session", { method: "DELETE" });
      } catch (error) {
        // Already signed out is fine. Anything else means the session may still be active.
        if (!(error instanceof ApiError && error.status === 401)) throw error;
      }
      switchTo(null);
    },
  };
  return <SessionContext value={session}>{children}</SessionContext>;
}

export function useSession(): Session {
  const session = useContext(SessionContext);
  if (!session) throw new Error("useSession needs a SessionProvider");
  return session;
}
