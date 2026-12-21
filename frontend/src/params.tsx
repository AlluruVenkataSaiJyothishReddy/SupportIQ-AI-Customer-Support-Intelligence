import { useSearchParams } from "react-router";
import type { Range } from "./api/types";
import { Segmented } from "./components/ui";

/** Reads and changes the address, so a filtered page can be bookmarked and shared. */
export function useAddress() {
  const [params, setParams] = useSearchParams();
  const set = (changes: Record<string, string | undefined>) =>
    setParams(
      (current) => {
        for (const [key, value] of Object.entries(changes)) {
          if (value) current.set(key, value);
          else current.delete(key);
        }
        return current;
      },
      { replace: true },
    );
  return [params, set] as const;
}

const RANGES: { value: Range; label: string }[] = [
  { value: "30d", label: "30 days" },
  { value: "13w", label: "13 weeks" },
  { value: "6m", label: "6 months" },
  { value: "12m", label: "12 months" },
];

export function useRange(): [Range, (range: Range) => void] {
  const [params, set] = useAddress();
  const range = RANGES.find((r) => r.value === params.get("range"))?.value ?? "6m";
  return [range, (next) => set({ range: next })];
}

export function RangePicker() {
  const [range, setRange] = useRange();
  return <Segmented label="Period" options={RANGES} value={range} onChange={setRange} />;
}
