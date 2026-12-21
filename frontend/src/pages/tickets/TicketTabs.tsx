import { useWaitingForYou } from "../../approvals";
import { CountBadge } from "../../components/CountBadge";
import { Tabs } from "../../components/Tabs";

export function TicketTabs() {
  const waiting = useWaitingForYou();
  return (
    <Tabs
      label="Tickets and approvals"
      tabs={[
        { to: "/tickets", title: "Tickets" },
        {
          to: "/tickets/approvals",
          title: "Approvals",
          badge: <CountBadge value={waiting} meaning="waiting for your decision" />,
        },
      ]}
    />
  );
}
