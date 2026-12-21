import { useQuery } from "@tanstack/react-query";
import { Plus, Search } from "lucide-react";
import { type FormEvent, useState } from "react";
import { api } from "../api/client";
import type { KnowledgeDocument, Passage, SearchResult } from "../api/types";
import { useSession } from "../auth/session";
import { useChange } from "../change";
import { SourceName } from "../components/Sources";
import {
  Badge,
  Card,
  DialogForm,
  Empty,
  Notice,
  Pending,
  TableHead,
  TableScroll,
  type Tone,
  buttonStyle,
  fieldStyle,
  primaryStyle,
} from "../components/ui";
import { useDataset } from "../dataset";
import { shortDate } from "../format";

const STATUS: Record<string, { tone: Tone; label: string }> = {
  processing: { tone: "info", label: "Reading…" },
  ready: { tone: "good", label: "Ready" },
  failed: { tone: "critical", label: "Failed" },
  blocked: { tone: "critical", label: "Blocked" },
};
const SAFETY: Record<string, string> = {
  safe: "Checked",
  unknown: "Not fully checked",
  blocked: "Attack found",
};
const size = (bytes: number) =>
  bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;

export function KnowledgePage() {
  const { can } = useSession();
  const { dataset } = useDataset();
  const canManage = can("knowledge.manage");
  const documents = useQuery({
    queryKey: ["documents", dataset],
    queryFn: () => api<KnowledgeDocument[]>("/knowledge/documents", { query: { dataset } }),
    refetchInterval: ({ state }) => (state.data?.some((d) => d.status === "processing") ? 1500 : false),
  });
  const add = useChange((body: FormData) => api("/knowledge/documents", { method: "POST", body }));
  const remove = useChange((id: string) => api(`/knowledge/documents/${id}`, { method: "DELETE" }));
  const [adding, setAdding] = useState(false);
  const [removing, setRemoving] = useState<KnowledgeDocument | null>(null);
  const [reading, setReading] = useState<KnowledgeDocument | null>(null);

  return (
    <div className="space-y-5">
      <TryQuestion key={dataset} />
      <Card
        title="Documents"
        action={
          canManage && (
            <button type="button" onClick={() => setAdding(true)} className={primaryStyle}>
              <Plus aria-hidden className="size-4" /> Add document
            </button>
          )
        }
      >
        {!documents.data ? (
          <Pending query={documents} />
        ) : documents.data.length === 0 ? (
          <Empty>
            {dataset === "live"
              ? "No documents yet. Until you add some, the chatbot passes every live question to a person."
              : "No demo articles. Run the seed-demo command to add them."}
          </Empty>
        ) : (
          <TableScroll label="Documents">
            <table className="w-full min-w-[44rem] text-left text-sm">
              <TableHead columns={["Title", "File", "Added", "Status", "Security check", "Passages", "Actions"]} />
              <tbody>
                {documents.data.map((d) => (
                  <tr key={d.id} className="border-line border-t align-top">
                    <td className="py-2.5 pr-4">{d.title}</td>
                    <td className="break-all py-2.5 pr-4 text-ink-2">
                      {d.filename} <span className="text-ink-3">({size(d.size_bytes)})</span>
                    </td>
                    <td className="whitespace-nowrap py-2.5 pr-4 text-ink-2">{shortDate(d.created_at)}</td>
                    <td className="py-2.5 pr-4">
                      <Badge tone={STATUS[d.status]?.tone ?? "neutral"}>{STATUS[d.status]?.label ?? d.status}</Badge>
                      {d.status_reason && <p className="mt-1 max-w-56 text-ink-2 text-xs">{d.status_reason}</p>}
                    </td>
                    <td className="py-2.5 pr-4 text-ink-2">
                      {["ready", "blocked"].includes(d.status) ? SAFETY[d.security_state] : ""}
                    </td>
                    <td className="py-2.5 pr-4 tabular-nums">{d.passages}</td>
                    <td className="py-1.5">
                      <span className="flex justify-end gap-2">
                        {d.passages > 0 && (
                          <button type="button" aria-label={`Read ${d.title}`} onClick={() => setReading(d)} className={buttonStyle}>
                            Read
                          </button>
                        )}
                        {canManage && d.status !== "processing" && (
                          <button type="button" aria-label={`Delete ${d.title}`} onClick={() => setRemoving(d)} className={buttonStyle}>
                            Delete
                          </button>
                        )}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
        )}
        {documents.data?.some((d) => d.security_state === "unknown" && d.status === "ready") && (
          <p className="mt-4 text-ink-3 text-xs">
            “Not fully checked” means the fixed rules found no hidden instructions, but the AI security check did
            not run or finish. The chatbot may quote these documents, but it still cannot act on its own.
          </p>
        )}
      </Card>
      {reading && <Reader document={reading} onClose={() => setReading(null)} />}
      {adding && (
        <DialogForm
          title="Add a document"
          action="Add document"
          onClose={() => setAdding(false)}
          onSubmit={(form) => {
            form.set("dataset", dataset);
            return add.mutateAsync(form);
          }}
        >
          <Notice>
            The chatbot may quote anything in this file to customers. Do not add confidential documents. If an AI
            key is set, the text is also sent to the AI provider.
          </Notice>
          <label className="block text-ink-2 text-sm">
            PDF, TXT or MD file, up to 5 MB
            <input name="file" type="file" required accept=".pdf,.txt,.md" className={`${fieldStyle} py-2`} />
          </label>
          <label className="block text-ink-2 text-sm">
            Title (optional)
            <input name="title" maxLength={300} className={fieldStyle} />
          </label>
        </DialogForm>
      )}
      {removing && (
        <DialogForm
          title={`Delete “${removing.title}”?`}
          action="Delete"
          onClose={() => setRemoving(null)}
          onSubmit={() => remove.mutateAsync(removing.id)}
        >
          <p className="text-ink-2 text-sm">
            The chatbot stops using it at once. Earlier answers keep the short excerpts they quoted.
          </p>
        </DialogForm>
      )}
    </div>
  );
}

function Reader({ document, onClose }: { document: KnowledgeDocument; onClose: () => void }) {
  const passages = useQuery({
    queryKey: ["passages", document.id],
    queryFn: () => api<Passage[]>(`/knowledge/documents/${document.id}/passages`),
  });
  return (
    <Card
      title={document.title}
      action={
        <button type="button" onClick={onClose} className={buttonStyle}>
          Close
        </button>
      }
    >
      {passages.data ? (
        <ol className="space-y-4 text-sm">
          {passages.data.map((p) => (
            <li key={p.position} className="border-line border-l-2 pl-3">
              <SourceName source={{ title: `Passage ${p.position + 1}`, heading: p.heading, page: p.page }} />
              <p className="mt-1 whitespace-pre-wrap break-words text-ink-2">{p.content}</p>
            </li>
          ))}
        </ol>
      ) : (
        <Pending query={passages} />
      )}
    </Card>
  );
}

function TryQuestion() {
  const { dataset } = useDataset();
  const [question, setQuestion] = useState("");
  const results = useQuery({
    queryKey: ["knowledge-search", dataset, question],
    queryFn: () => api<SearchResult[]>("/knowledge/search", { query: { dataset, q: question } }),
    enabled: question !== "",
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setQuestion(String(new FormData(event.currentTarget).get("q")).trim());
  }
  return (
    <Card title="Try a question">
      <form onSubmit={submit} role="search" className="flex items-end gap-2">
        <label className="min-w-0 flex-1 text-ink-2 text-sm">
          See which passages the chatbot would get
          <input
            name="q"
            type="search"
            required
            minLength={2}
            maxLength={500}
            placeholder="How long does a refund take?"
            className={fieldStyle}
          />
        </label>
        <button type="submit" className={`${buttonStyle} min-h-10`}>
          <Search aria-hidden className="size-4" /> Search
        </button>
      </form>
      {question &&
        (!results.data ? (
          <Pending query={results} />
        ) : results.data.length === 0 ? (
          <Empty>Nothing similar was found, so the chatbot would pass this question to a person.</Empty>
        ) : (
          <ol className="mt-5 space-y-4 text-sm">
            {results.data.map((r) => (
              <li key={r.number} className="border-line border-l-2 pl-3">
                <div className="flex justify-between gap-3">
                  <SourceName source={r} />
                  <span className="shrink-0 text-ink-3 text-xs">{Math.round(r.similarity * 100)}% similar</span>
                </div>
                <p className="mt-1 whitespace-pre-wrap break-words text-ink-2">{r.excerpt}</p>
              </li>
            ))}
          </ol>
        ))}
    </Card>
  );
}
