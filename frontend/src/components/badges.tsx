import { words } from "../format";
import { Badge, type Tone } from "./ui";

const STATUS: Record<string, Tone> = {
  open: "info",
  in_progress: "info",
  waiting_on_customer: "warning",
  escalated: "critical",
  resolved: "good",
};
const PRIORITY: Record<string, Tone> = { high: "warning", urgent: "critical" };
const SENTIMENT: Record<string, Tone> = { positive: "good", negative: "critical" };

export function StatusBadge({ status }: { status: string }) {
  return (
    <Badge tone={STATUS[status] ?? "neutral"}>
      {status === "waiting_on_customer" ? "Waiting" : words(status)}
    </Badge>
  );
}

export function PriorityBadge({ priority }: { priority: string }) {
  return <Badge tone={PRIORITY[priority] ?? "neutral"}>{words(priority)}</Badge>;
}

export function SentimentBadge({ sentiment }: { sentiment: string | null }) {
  if (!sentiment) return <span className="text-ink-3 text-sm">Not assessed</span>;
  return <Badge tone={SENTIMENT[sentiment] ?? "neutral"}>{words(sentiment)}</Badge>;
}
