import { useInfiniteQuery } from "@tanstack/react-query";
import { api } from "../../api/client";
import type { AuditEntry } from "../../api/types";
import { Badge, Card, Empty, Pending, TableHead, TableScroll, type Tone, buttonStyle } from "../../components/ui";
import { dateTime, words } from "../../format";

const LIMIT = 50;
const TONES: Record<string, Tone> = { success: "good", denied: "warning", failure: "critical", error: "critical" };

const text = (value: unknown) => (typeof value === "string" ? value : JSON.stringify(value));

export function AuditLog() {
  const log = useInfiniteQuery({
    queryKey: ["audit"],
    queryFn: ({ pageParam }) =>
      api<AuditEntry[]>("/audit-logs", { query: { limit: LIMIT, before_id: pageParam } }),
    initialPageParam: undefined as number | undefined,
    getNextPageParam: (page) => (page.length === LIMIT ? page.at(-1)?.id : undefined),
  });
  const entries = log.data?.pages.flat();
  return (
    <Card title="Audit log">
      {!entries ? (
        <Pending query={log} />
      ) : entries.length === 0 ? (
        <Empty>Nothing has been recorded yet.</Empty>
      ) : (
        <>
          <TableScroll label="Audit log">
            <table className="w-full min-w-[44rem] text-left text-sm">
              <TableHead columns={["Time", "Who", "What", "Result", "Details"]} />
              <tbody>
                {entries.map((e) => (
                  <tr key={e.id} className="border-line border-t align-top">
                    <td className="whitespace-nowrap py-2.5 pr-4 text-ink-2">{dateTime(e.occurred_at)}</td>
                    <td className="py-2.5 pr-4">{e.actor_name ?? "No signed-in user"}</td>
                    <td className="py-2.5 pr-4">{words(e.event.replaceAll(".", " "))}</td>
                    <td className="py-2.5 pr-4">
                      <Badge tone={TONES[e.outcome] ?? "neutral"}>{words(e.outcome)}</Badge>
                    </td>
                    <td className="break-all py-2.5 text-ink-2 text-xs">
                      {Object.entries(e.detail)
                        .map(([key, value]) => `${words(key)}: ${text(value)}`)
                        .join(" · ")}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
          {log.hasNextPage && (
            <button
              type="button"
              disabled={log.isFetchingNextPage}
              onClick={() => log.fetchNextPage()}
              className={`${buttonStyle} mt-4 self-center`}
            >
              {log.isFetchingNextPage ? "Loading…" : "Show older entries"}
            </button>
          )}
        </>
      )}
    </Card>
  );
}
