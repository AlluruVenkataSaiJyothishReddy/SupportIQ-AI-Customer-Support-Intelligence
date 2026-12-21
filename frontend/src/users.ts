import { useQuery } from "@tanstack/react-query";
import { api } from "./api/client";
import type { ManagedUser } from "./api/types";
import { useSession } from "./auth/session";

/** Every account, for people who may manage them. */
export function useUsers() {
  const { can } = useSession();
  return useQuery({
    queryKey: ["users"],
    queryFn: () => api<ManagedUser[]>("/users"),
    enabled: can("users.manage"),
    refetchInterval: 60_000, // someone may sign up at any time
  });
}

/** People who signed up and wait for an admin to let them in. */
export const useSignUps = () => useUsers().data?.filter((u) => u.awaiting_approval) ?? [];
