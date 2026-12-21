import { useQuery } from "@tanstack/react-query";
import { type FormEvent } from "react";
import { api } from "../../api/client";
import type { SecurityEvent } from "../../api/types";
import { useSession } from "../../auth/session";
import { useChange } from "../../change";
import { Badge, Card, Empty, Pending, TableHead, TableScroll, type Tone, fieldStyle, primaryStyle } from "../../components/ui";
import { dateTime, words } from "../../format";

const TONES: Record<string, Tone> = { safe: "good", blocked: "critical", unknown: "warning" };
const MEANING: Record<string, string> = {
  safe: "No attack was found.",
  blocked: "This looks like an attempt to give the AI hidden instructions.",
  unknown: "It could not be checked fully, so it is not treated as safe.",
};

export function SecurityChecks() {
  const { can } = useSession();
  const events = useQuery({
    queryKey: ["security-events"],
    queryFn: () => api<SecurityEvent[]>("/security/events"),
  });
  return (
    <div className="space-y-5">
      {can("security.scan") && <TryIt />}
      <Card title="Latest checks">
        {events.data ? (
          events.data.length ? (
            <TableScroll label="Latest checks">
              <table className="w-full min-w-[36rem] text-left text-sm">
                <TableHead columns={["Time", "Result", "Why", "From", "Length"]} />
                <tbody>
                  {events.data.map((e) => (
                    <tr key={e.id} className="border-line border-t">
                      <td className="whitespace-nowrap py-2.5 pr-4 text-ink-2">{dateTime(e.created_at)}</td>
                      <td className="pr-4">
                        <Badge tone={TONES[e.state] ?? "neutral"}>{words(e.state)}</Badge>
                      </td>
                      <td className="pr-4">{words(e.reason)}</td>
                      <td className="pr-4 text-ink-2">{words(e.source)}</td>
                      <td className="text-ink-2 tabular-nums">{e.text_length}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableScroll>
          ) : (
            <Empty>Nothing has been checked yet.</Empty>
          )
        ) : (
          <Pending query={events} />
        )}
      </Card>
    </div>
  );
}

function TryIt() {
  const scan = useChange((text: string) => api<SecurityEvent>("/security/scan", { method: "POST", body: { text } }));
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    scan.mutate(String(new FormData(event.currentTarget).get("text")));
  }
  return (
    <Card title="Check a text for prompt injection">
      <form onSubmit={submit}>
        <label className="block text-ink-2 text-sm">
          Text
          <textarea name="text" required maxLength={8000} rows={3} className={`${fieldStyle} py-2`} />
        </label>
        <div className="mt-3 flex flex-wrap items-center gap-4">
          <button type="submit" disabled={scan.isPending} className={primaryStyle}>
            {scan.isPending ? "Checking…" : "Check"}
          </button>
          {scan.error ? (
            <p role="alert" className="text-critical text-sm">
              {scan.error.message}
            </p>
          ) : (
            scan.data && (
              <p role="status" className="flex flex-wrap items-center gap-2 text-sm">
                <Badge tone={TONES[scan.data.state] ?? "neutral"}>{words(scan.data.state)}</Badge>
                {MEANING[scan.data.state]}
              </p>
            )
          )}
        </div>
      </form>
    </Card>
  );
}
