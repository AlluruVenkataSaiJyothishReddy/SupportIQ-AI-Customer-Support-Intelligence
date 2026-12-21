import { useQuery } from "@tanstack/react-query";
import { Bot, Search } from "lucide-react";
import { type FormEvent, useEffect, useRef } from "react";
import { Link } from "react-router";
import { api } from "../api/client";
import type { ConversationDetail, ConversationPage } from "../api/types";
import { Messages } from "../components/Messages";
import { PAGE_SIZE, Pager, usePage } from "../components/Pager";
import { Badge, Card, Empty, Notice, Pending, Segmented, buttonStyle, fieldStyle } from "../components/ui";
import { keepWithin, useDataset } from "../dataset";
import { shortDate, words } from "../format";
import { useAddress } from "../params";

const HANDLED = [
  { value: "", label: "All" },
  { value: "ai", label: "By AI" },
  { value: "human", label: "By agents" },
];

export function ChatPage() {
  const { dataset } = useDataset();
  const [params, set] = useAddress();
  const page = usePage();
  const handledBy = HANDLED.find((h) => h.value === params.get("by"))?.value ?? "";
  const search = params.get("search") ?? "";
  const selected = params.get("open");
  const query = {
    dataset,
    handled_by: handledBy || undefined,
    search: search || undefined,
    limit: PAGE_SIZE,
    offset: (page - 1) * PAGE_SIZE,
  };
  const list = useQuery({
    queryKey: ["conversations", dataset, query],
    queryFn: () => api<ConversationPage>("/conversations", { query }),
    placeholderData: keepWithin(dataset),
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    set({ search: String(new FormData(event.currentTarget).get("search")).trim(), page: undefined });
  }

  return (
    <>
      <div className="mb-5">
        <Notice>
          <p className="flex items-start gap-2.5">
            <Bot aria-hidden className="mt-0.5 size-4 shrink-0 text-accent-soft" />
            <span>
              <strong className="font-semibold">The chatbot and voice input are not built yet.</strong> They
              come with the AI engine. Until then you can read past conversations here, and reply from
              the ticket.
            </span>
          </p>
        </Notice>
      </div>
      <div className="grid gap-5 lg:grid-cols-[22rem_minmax(0,1fr)]">
        <Card title="Conversations">
          <form onSubmit={submit} role="search" key={search} className="flex items-end gap-2">
            <label className="min-w-0 flex-1 text-ink-2 text-sm">
              Search
              <input
                name="search"
                type="search"
                maxLength={100}
                defaultValue={search}
                placeholder="Customer or message"
                className={fieldStyle}
              />
            </label>
            <button type="submit" aria-label="Search" className={`${buttonStyle} min-h-10`}>
              <Search aria-hidden className="size-4" />
            </button>
          </form>
          <div className="my-4">
            <Segmented
              label="Handled"
              options={HANDLED}
              value={handledBy}
              onChange={(value) => set({ by: value, page: undefined })}
            />
          </div>
          {list.data ? (
            list.data.total === 0 ? (
              <Empty>No conversations found.</Empty>
            ) : (
              <>
                <ul className="-mx-2 max-h-[34rem] space-y-1 overflow-y-auto px-2 py-1">
                  {list.data.items.map((c) => (
                    <li key={c.id}>
                      <button
                        type="button"
                        aria-current={c.id === selected}
                        onClick={() => set({ open: c.id })}
                        className="w-full rounded-lg px-3 py-2.5 text-left text-sm hover:bg-raised aria-[current=true]:bg-raised"
                      >
                        <span className="flex justify-between gap-2">
                          <span className="truncate font-medium">{c.customer.name}</span>
                          <span className="shrink-0 text-ink-3 text-xs">{shortDate(c.created_at)}</span>
                        </span>
                        <span className="mt-0.5 block truncate text-ink-2">{c.preview || "No messages"}</span>
                      </button>
                    </li>
                  ))}
                </ul>
                <Pager total={list.data.total} noun="conversations" />
              </>
            )
          ) : (
            <Pending query={list} />
          )}
        </Card>
        {selected ? (
          <Viewer key={selected} id={selected} />
        ) : (
          <Card title="Messages">
            <Empty>Choose a conversation to read it.</Empty>
          </Card>
        )}
      </div>
    </>
  );
}

function Viewer({ id }: { id: string }) {
  const conversation = useQuery({
    queryKey: ["conversation", id],
    queryFn: () => api<ConversationDetail>(`/conversations/${encodeURIComponent(id)}`),
  });
  const { data } = conversation;
  const card = useRef<HTMLDivElement>(null);
  const loaded = data !== undefined;
  // On small screens the messages are below the list, out of sight.
  useEffect(() => {
    if (loaded) card.current?.scrollIntoView?.({ block: "nearest" });
  }, [loaded]);
  if (!data) {
    return (
      <Card title="Messages">
        <Pending query={conversation} />
      </Card>
    );
  }
  return (
    <div ref={card} className="min-w-0">
    <Card
      title={data.customer.name}
      action={
        <span className="flex items-center gap-2">
          {data.is_demo && <Badge tone="warning">Demo</Badge>}
          <Badge tone="info">{data.handled_by === "ai" ? "Handled by AI" : "Handled by an agent"}</Badge>
        </span>
      }
    >
      <p className="-mt-2 mb-5 text-ink-3 text-sm">
        {words(data.channel)}
        {data.ticket_id && (
          <>
            {" · "}
            <Link to={`/tickets/${data.ticket_id}`} className="text-accent-soft underline underline-offset-2">
              {data.ticket_reference}
            </Link>
          </>
        )}
      </p>
      <Messages messages={data.messages} />
    </Card>
    </div>
  );
}
