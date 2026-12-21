import { useQuery } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { type FormEvent, useState } from "react";
import { NO_KEY, useAIReady } from "../../ai";
import { api } from "../../api/client";
import type { ConversationPage } from "../../api/types";
import { useSession } from "../../auth/session";
import { PAGE_SIZE, Pager, usePage } from "../../components/Pager";
import { Card, Empty, Notice, Pending, Segmented, buttonStyle, fieldStyle, primaryStyle } from "../../components/ui";
import { keepWithin, useDataset } from "../../dataset";
import { shortDate } from "../../format";
import { useAddress } from "../../params";
import { ChatPanel } from "./ChatPanel";
import { NewChat } from "./NewChat";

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
  const selected = params.get("ticket");
  const { can } = useSession();
  const ready = useAIReady();
  const [starting, setStarting] = useState(false);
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
      {ready === false && (
        <div className="mb-5">
          <Notice tone="warning">
            <strong className="font-semibold">The chatbot is off.</strong> {NO_KEY} You can still read past
            conversations.
          </Notice>
        </div>
      )}
      <div className="grid gap-5 lg:grid-cols-[22rem_minmax(0,1fr)]">
        <Card
          title="Conversations"
          action={
            can("ai.use") && (
              <button type="button" disabled={!ready} onClick={() => setStarting(true)} className={primaryStyle}>
                <Plus aria-hidden className="size-4" /> New chat
              </button>
            )
          }
        >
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
                        disabled={!c.ticket_id}
                        aria-current={c.ticket_id === selected}
                        onClick={() => set({ ticket: c.ticket_id ?? undefined })}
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
          <ChatPanel key={selected} ticketId={selected} />
        ) : (
          <Card title="Messages">
            <Empty>Choose a conversation, or start a new chat.</Empty>
          </Card>
        )}
      </div>
      {starting && <NewChat onClose={() => setStarting(false)} onCreated={(ticket) => set({ ticket, page: undefined })} />}
    </>
  );
}
