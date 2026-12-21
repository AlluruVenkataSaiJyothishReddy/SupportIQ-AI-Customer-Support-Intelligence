import { useQuery } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState } from "react";
import { api, download } from "../api/client";
import type { Report } from "../api/types";
import { useSession } from "../auth/session";
import { Card, Empty, Pending, Segmented, TableHead, TableScroll, primaryStyle } from "../components/ui";
import { useDataset } from "../dataset";
import { NO_DATA, count, words } from "../format";
import { RangePicker, useAddress, useRange } from "../params";

const KINDS = [
  { value: "tickets", label: "Tickets", title: "Every ticket opened in the period" },
  { value: "satisfaction", label: "Satisfaction", title: "Customer ratings on resolved tickets" },
  { value: "ai", label: "AI performance", title: "What AI resolved, and how it was rated" },
  { value: "resolution", label: "Resolution", title: "Resolution by category" },
  { value: "approvals", label: "Approvals", title: "Refund and cancellation requests, and who decided them" },
];

// The CSV file keeps the raw values, which are better for sorting and formulas.
const READABLE = new Set(["Category", "Priority", "Status", "AI involvement", "Action", "Result", "Order system", "Proposed by AI"]);

export function ReportsPage() {
  const { can } = useSession();
  if (!can("reports.read")) return <Empty>Only managers and admins can open reports.</Empty>;
  return <Reports />;
}

function Reports() {
  const { dataset } = useDataset();
  const [range] = useRange();
  const [params, set] = useAddress();
  const kind = KINDS.find((k) => k.value === params.get("report")) ?? KINDS[0]!;
  const query = { dataset, range };
  const report = useQuery({
    queryKey: ["reports", kind.value, query],
    queryFn: () => api<Report>(`/reports/${kind.value}`, { query }),
  });
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  async function save() {
    setSaving(true);
    setMessage(null);
    try {
      const headers = await download(`/reports/${kind.value}`, { ...query, format: "csv" });
      if (headers.get("X-Truncated") === "true") {
        setMessage("The file holds only the newest 10,000 rows. Choose a shorter period for the rest.");
      }
    } catch (error) {
      setMessage(`Not downloaded. ${error instanceof Error ? error.message : ""}`);
    }
    setSaving(false);
  }

  const { data } = report;
  return (
    <>
      <div className="mb-5 flex flex-wrap gap-3">
        <Segmented label="Report" options={KINDS} value={kind.value} onChange={(value) => set({ report: value })} />
        <RangePicker />
      </div>
      <Card
        title={kind.title}
        action={
          <button type="button" disabled={saving || !data?.total} onClick={save} className={primaryStyle}>
            <Download aria-hidden className="size-4" /> {saving ? "Preparing…" : "Download CSV"}
          </button>
        }
      >
        {message && (
          <p role="alert" className="mb-4 text-critical text-sm">
            {message}
          </p>
        )}
        {!data ? (
          <Pending query={report} />
        ) : data.total === 0 ? (
          <Empty>Nothing to report for this period.</Empty>
        ) : (
          <>
            <TableScroll label={kind.title}>
              <table className="w-full text-left text-sm">
                <TableHead columns={data.columns} />
                <tbody className="tabular-nums">
                  {data.rows.map((row, i) => (
                    // Rows have no id and never change order.
                    // oxlint-disable-next-line react/no-array-index-key
                    <tr key={i} className="border-line border-t">
                      {row.map((cell, column) => (
                        <td key={data.columns[column]} className="max-w-72 truncate whitespace-nowrap py-2 pr-4">
                          {typeof cell === "string" && READABLE.has(data.columns[column] ?? "") ? words(cell) : (cell ?? NO_DATA)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableScroll>
            {data.total > data.rows.length && (
              <p className="mt-4 text-ink-3 text-sm">
                Showing the first {count(data.rows.length)} of {count(data.total)} rows. The CSV file has them all.
              </p>
            )}
          </>
        )}
      </Card>
    </>
  );
}
