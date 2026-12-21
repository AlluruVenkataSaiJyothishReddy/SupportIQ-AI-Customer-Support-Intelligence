import { useQuery } from "@tanstack/react-query";
import { type ReactNode, createContext, useContext, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { api } from "./api/client";
import type { Dataset } from "./api/types";
import { Pending, Segmented } from "./components/ui";

const KEY = "supportiq-dataset";
const OPTIONS: { value: Dataset; label: string }[] = [
  { value: "live", label: "Live data" },
  { value: "demo", label: "Demo data" },
];

interface Value {
  dataset: Dataset;
  choose: (dataset: Dataset) => void;
}
const Context = createContext<Value | null>(null);

function remembered(): Dataset | undefined {
  return OPTIONS.find((o) => o.value === localStorage.getItem(KEY))?.value;
}

/** Until someone chooses, the server decides: live data once there is any, otherwise demo. */
export function DatasetProvider({ children }: { children: ReactNode }) {
  const [chosen, setChosen] = useState(remembered);
  const query = useQuery({
    queryKey: ["datasets"],
    queryFn: () => api<{ default: Dataset }>("/datasets"),
    enabled: !chosen,
    // The data on screen must not switch by itself while someone is working.
    staleTime: Number.POSITIVE_INFINITY,
  });
  const dataset = chosen ?? query.data?.default;
  if (!dataset) return <Pending query={query} />;
  const choose = (next: Dataset) => {
    localStorage.setItem(KEY, next);
    setChosen(next);
  };
  return <Context value={{ dataset, choose }}>{children}</Context>;
}

/** While new figures load, keep showing the old ones, but never figures from the other dataset
 * under this one's label. The dataset must be part of the query key. */
export const keepWithin =
  (dataset: Dataset) =>
  <T,>(previous: T | undefined, query?: { queryKey: readonly unknown[] }) =>
    query?.queryKey.includes(dataset) ? previous : undefined;

export function useDataset(): Value {
  const value = useContext(Context);
  if (!value) throw new Error("useDataset needs a DatasetProvider");
  return value;
}

export function DatasetSwitch({ className = "" }: { className?: string }) {
  const { dataset, choose } = useDataset();
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  return (
    <div className={className}>
      <Segmented
        label="Data"
        options={OPTIONS}
        value={dataset}
        onChange={(next) => {
          choose(next);
          // Filters and selections belong to the other data; only the period carries over.
          const range = new URLSearchParams(search).get("range");
          void navigate({ pathname, search: range ? `?range=${range}` : "" }, { replace: true });
        }}
      />
    </div>
  );
}
