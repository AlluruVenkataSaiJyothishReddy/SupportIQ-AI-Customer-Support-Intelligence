import { useMutation, useQueryClient } from "@tanstack/react-query";

/** A request that changes something. Afterwards everything on screen is fetched again, also when
 * the change was refused, because a refusal often means someone else changed it first. */
export function useChange<Input, Output>(send: (input: Input) => Promise<Output>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: send,
    onSettled: () =>
      client.invalidateQueries({ predicate: ({ queryKey }) => !["me", "datasets"].includes(String(queryKey[0])) }),
  });
}
