import { useQuery } from "@tanstack/react-query";
import { api } from "./api/client";
import type { ApprovalFigures, Range } from "./api/types";
import { useSession } from "./auth/session";
import { useDataset } from "./dataset";

export function useApprovalFigures(range: Range, enabled = true) {
  const { dataset } = useDataset();
  return useQuery({
    queryKey: ["approvals", "figures", dataset, range],
    queryFn: () => api<ApprovalFigures>("/approvals/figures", { query: { dataset, range } }),
    enabled,
    refetchInterval: 60_000, // other people ask for and decide requests
  });
}

/** Requests the signed-in user could decide now, in the data being shown. */
export function useWaitingForYou(): number {
  const { can } = useSession();
  const decides = can("approvals.decide.refund") || can("approvals.decide.cancel_order");
  return useApprovalFigures("30d", decides).data?.waiting_for_you ?? 0;
}
