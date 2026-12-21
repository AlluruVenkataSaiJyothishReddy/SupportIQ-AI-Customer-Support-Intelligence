import { useQuery } from "@tanstack/react-query";
import { api } from "../../api/client";
import type { Approval } from "../../api/types";
import { useSession } from "../../auth/session";
import { Card, Empty, Pending, Segmented } from "../../components/ui";
import { useDataset } from "../../dataset";
import { useAddress } from "../../params";
import { ApprovalFigures } from "./ApprovalFigures";
import { ApprovalItem } from "./ApprovalItem";
import { TicketTabs } from "./TicketTabs";

const LIMIT = 100;

export function ApprovalsPage() {
  const { can } = useSession();
  const { dataset } = useDataset();
  const [params, set] = useAddress();
  const show = params.get("show") === "all" ? "all" : "pending";
  const query = { dataset, status: show === "pending" ? "pending" : undefined, limit: LIMIT };
  const approvals = useQuery({
    queryKey: ["approvals", query],
    queryFn: () => api<Approval[]>("/approvals", { query }),
    refetchInterval: 30_000, // requests expire, and other people decide them
  });
  return (
    <>
      <TicketTabs />
      <Card
        title={can("approvals.read_all") ? "Refund and cancellation requests" : "Your refund and cancellation requests"}
        action={
          <Segmented
            label="Show"
            options={[
              { value: "pending", label: "Waiting" },
              { value: "all", label: "All" },
            ]}
            value={show}
            onChange={(value) => set({ show: value === "all" ? "all" : undefined })}
          />
        }
      >
        {approvals.data ? (
          approvals.data.length > 0 ? (
            <>
              <ul className="space-y-4">
                {approvals.data.map((approval) => (
                  <ApprovalItem key={approval.id} approval={approval} showTicket />
                ))}
              </ul>
              {approvals.data.length === LIMIT && (
                <p className="mt-4 text-ink-3 text-sm">Only the latest {LIMIT} are shown.</p>
              )}
            </>
          ) : (
            <Empty>
              {show === "pending"
                ? "Nothing is waiting for approval."
                : "No requests yet. Open a ticket that has an order to make one."}
            </Empty>
          )
        ) : (
          <Pending query={approvals} />
        )}
      </Card>
      <div className="mt-5">
        <ApprovalFigures own={!can("approvals.read_all")} />
      </div>
    </>
  );
}
