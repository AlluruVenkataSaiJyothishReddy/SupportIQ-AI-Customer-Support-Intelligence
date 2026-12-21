import { useParams } from "react-router";
import { useSession } from "../../auth/session";
import { CountBadge } from "../../components/CountBadge";
import { Tabs } from "../../components/Tabs";
import { Empty } from "../../components/ui";
import { useSignUps } from "../../users";
import { AuditLog } from "./AuditLog";
import { Profile } from "./Profile";
import { SecurityChecks } from "./SecurityChecks";
import { System } from "./System";
import { Users } from "./Users";

const TABS = [
  { path: "", title: "Your account", Panel: Profile },
  { path: "users", title: "Users and roles", Panel: Users, needs: "users.manage" },
  { path: "system", title: "AI and integrations", Panel: System, needs: "audit.read" },
  { path: "security", title: "Security checks", Panel: SecurityChecks, needs: "audit.read" },
  { path: "audit", title: "Audit log", Panel: AuditLog, needs: "audit.read" },
];

export function SettingsPage() {
  const { can } = useSession();
  const signUps = useSignUps().length;
  const { tab = "" } = useParams();
  const allowed = TABS.filter((t) => !t.needs || can(t.needs));
  const current = allowed.find((t) => t.path === tab);
  return (
    <>
      <Tabs
        label="Settings"
        tabs={allowed.map((t) => ({
          to: t.path ? `/settings/${t.path}` : "/settings",
          title: t.title,
          badge: t.path === "users" && <CountBadge value={signUps} meaning="waiting for an account" />,
        }))}
      />
      {current ? <current.Panel /> : <Empty>There is nothing here that your role can open.</Empty>}
    </>
  );
}
