import { useQuery } from "@tanstack/react-query";
import { api } from "./api/client";

export const NO_KEY = "AI is not set up. An administrator must add an AI key on the server.";

/** Whether an AI key is configured. Undefined while loading. */
export function useAIReady(): boolean | undefined {
  const status = useQuery({
    queryKey: ["ai-status"],
    queryFn: () => api<{ ready: boolean }>("/ai/status"),
    staleTime: 5 * 60_000,
  });
  return status.data?.ready;
}
