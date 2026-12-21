import type { Message } from "../api/types";
import { dateTime } from "../format";
import { Sources } from "./Sources";
import { Empty } from "./ui";

export function Messages({ messages }: { messages: Message[] }) {
  if (messages.length === 0) return <Empty>No messages yet.</Empty>;
  return (
    <ol className="space-y-4">
      {messages.map((m) => (
        <li key={m.id} className={`max-w-[85%] ${m.sender === "customer" ? "" : "ml-auto"}`}>
          <p className="mb-1 flex flex-wrap gap-x-2 text-ink-3 text-xs">
            <span className="font-medium text-ink-2">{m.author}</span>
            <time dateTime={m.created_at}>{dateTime(m.created_at)}</time>
            {m.sentiment && <span>· {m.sentiment}</span>}
          </p>
          <p
            className={`whitespace-pre-wrap break-words rounded-xl px-4 py-2.5 text-sm ${
              m.sender === "customer" ? "bg-raised" : "border border-line bg-page"
            }`}
          >
            {m.body}
          </p>
          <Sources citations={m.citations} />
        </li>
      ))}
    </ol>
  );
}
