import { ChevronLeft, ChevronRight } from "lucide-react";
import { count } from "../format";
import { useAddress } from "../params";
import { buttonStyle } from "./ui";

export const PAGE_SIZE = 25;

export function usePage(): number {
  const [params] = useAddress();
  const page = Number(params.get("page"));
  return Number.isInteger(page) && page > 0 ? page : 1;
}

export function Pager({ total, noun }: { total: number; noun: string }) {
  const [, set] = useAddress();
  const page = usePage();
  const first = (page - 1) * PAGE_SIZE + 1;
  const last = Math.min(total, page * PAGE_SIZE);
  const go = (to: number) => set({ page: to > 1 ? String(to) : undefined });
  return (
    <nav aria-label="Pages" className="mt-4 flex flex-wrap items-center justify-between gap-3 text-ink-2 text-sm">
      <p>{first > total ? `No ${noun} on this page` : `${count(first)}–${count(last)} of ${count(total)} ${noun}`}</p>
      <div className="flex gap-2">
        <button type="button" disabled={page === 1} onClick={() => go(page - 1)} className={buttonStyle}>
          <ChevronLeft aria-hidden className="size-4" /> Newer
        </button>
        <button type="button" disabled={last >= total} onClick={() => go(page + 1)} className={buttonStyle}>
          Older <ChevronRight aria-hidden className="size-4" />
        </button>
      </div>
    </nav>
  );
}
