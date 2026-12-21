import { useQuery } from "@tanstack/react-query";
import { Mic, MicOff, Send, Volume2, VolumeX } from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import { NO_KEY, useAIReady } from "../../ai";
import { api } from "../../api/client";
import type { TicketDetail } from "../../api/types";
import { useSession } from "../../auth/session";
import { useChange } from "../../change";
import { Messages } from "../../components/Messages";
import { StatusBadge } from "../../components/badges";
import { Badge, Card, DialogForm, Pending, Select, buttonStyle, fieldStyle, primaryStyle } from "../../components/ui";
import { canSpeak, speak, useDictation } from "../../voice";

/** A ticket's conversation, where you can write to the chatbot as the customer. */
export function ChatPanel({ ticketId }: { ticketId: string }) {
  const ticket = useQuery({
    queryKey: ["ticket", ticketId],
    queryFn: () => api<TicketDetail>(`/tickets/${encodeURIComponent(ticketId)}`),
  });
  const card = useRef<HTMLDivElement>(null);
  const loaded = ticket.data !== undefined;
  // On small screens the messages are below the list, out of sight.
  useEffect(() => {
    if (loaded) card.current?.scrollIntoView?.({ block: "nearest" });
  }, [loaded]);

  const { data } = ticket;
  if (!data) {
    return (
      <Card title="Messages">
        <Pending query={ticket} />
      </Card>
    );
  }
  return (
    <div ref={card} className="min-w-0">
      <Card
        title={data.customer.name}
        action={
          <span className="flex flex-wrap items-center justify-end gap-2">
            {data.is_demo && <Badge tone="warning">Demo</Badge>}
            <StatusBadge status={data.status} />
          </span>
        }
      >
        <p className="-mt-2 mb-5 text-ink-3 text-sm">
          <Link to={`/tickets/${data.id}`} className="text-accent-soft underline underline-offset-2">
            {data.reference}
          </Link>{" "}
          {data.subject}
          {data.order_reference && ` · ${data.order_reference}`}
        </p>
        <Messages messages={data.messages} />
        <Composer ticket={data} />
      </Card>
    </div>
  );
}

/** Why the chatbot does not answer on this ticket, or null if it does. */
export function chatClosed(ticket: TicketDetail): string | null {
  if (ticket.status === "resolved") return "This ticket is resolved.";
  if (ticket.status === "escalated") return "This was passed to a person. Reply from the ticket.";
  if (ticket.messages.some((m) => m.sender === "agent")) {
    return "A person is handling this conversation, so the chatbot does not answer. Reply from the ticket.";
  }
  return null;
}

function Composer({ ticket }: { ticket: TicketDetail }) {
  const { can } = useSession();
  const ready = useAIReady();
  const [text, setText] = useState("");
  const [aloud, setAloud] = useState(false);
  const [ending, setEnding] = useState(false);
  const voice = useDictation((heard) => setText((t) => `${t} ${heard}`.trim()));
  const send = useChange((message: string) =>
    api<TicketDetail>(`/tickets/${ticket.id}/chat`, { method: "POST", body: { text: message } }),
  );
  const end = useChange((rating: number | null) =>
    api(`/tickets/${ticket.id}/chat/end`, { method: "POST", body: { rating } }),
  );

  const closed = chatClosed(ticket);
  if (!can("ai.use")) return null;
  if (closed) return <p className="mt-6 text-ink-3 text-sm">{closed}</p>;
  if (ready === false) return <p className="mt-6 text-warning text-sm">{NO_KEY}</p>;

  function submit(event: FormEvent) {
    event.preventDefault();
    send.mutate(text, {
      onSuccess: (updated) => {
        setText("");
        const reply = updated.messages.at(-1);
        if (aloud && reply?.sender === "ai") speak(reply.body);
      },
    });
  }

  return (
    <>
    <form onSubmit={submit} className="mt-6 border-line border-t pt-4">
      {send.isPending && (
        <div className="mb-4 text-sm">
          <p className="max-w-[85%] whitespace-pre-wrap break-words rounded-xl bg-raised px-4 py-2.5">{send.variables}</p>
          <p role="status" className="mt-2 text-ink-3">
            The assistant is answering…
          </p>
        </div>
      )}
      <label className="block text-ink-2 text-sm">
        Write as the customer
        <textarea
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              event.currentTarget.form?.requestSubmit();
            }
          }}
          required
          maxLength={2000}
          rows={2}
          className={`${fieldStyle} py-2`}
        />
      </label>
      {(send.error ?? voice.problem) && (
        <p role="alert" className="mt-2 text-critical text-sm">
          {send.error?.message ?? voice.problem}
        </p>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <button type="submit" disabled={send.isPending || !text.trim()} className={primaryStyle}>
          <Send aria-hidden className="size-4" /> Send
        </button>
        {voice.supported && (
          <button type="button" aria-pressed={voice.listening} onClick={voice.toggle} className={buttonStyle}>
            {voice.listening ? <MicOff aria-hidden className="size-4" /> : <Mic aria-hidden className="size-4" />}
            {voice.listening ? "Stop listening" : "Speak"}
          </button>
        )}
        {canSpeak() && (
          <button type="button" aria-pressed={aloud} onClick={() => setAloud(!aloud)} className={buttonStyle}>
            {aloud ? <Volume2 aria-hidden className="size-4" /> : <VolumeX aria-hidden className="size-4" />}
            Read replies aloud: {aloud ? "on" : "off"}
          </button>
        )}
        {ticket.messages.some((m) => m.sender === "ai") && (
          <button type="button" onClick={() => setEnding(true)} className={`${buttonStyle} ml-auto`}>
            Solved…
          </button>
        )}
      </div>
      <p className="mt-3 text-ink-3 text-xs">
        {voice.supported
          ? "Speech becomes text you can check before sending. Your browser may send the sound to its maker to do this."
          : "This browser cannot turn speech into text. Chrome, Edge and Safari can."}
      </p>
    </form>
      {ending && (
        <DialogForm
          title="Did the chatbot solve it?"
          action="Mark as solved"
          onClose={() => setEnding(false)}
          onSubmit={(form) => end.mutateAsync(Number(form.get("rating")) || null)}
        >
          <Select
            name="rating"
            label="Rating the customer gives"
            options={[
              { value: "", label: "No rating" },
              ...[5, 4, 3, 2, 1].map((n) => ({ value: String(n), label: `${n} of 5` })),
            ]}
          />
        </DialogForm>
      )}
    </>
  );
}
