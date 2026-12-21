import { AlertTriangle, RotateCw } from "lucide-react";
import type { ReactNode } from "react";

export function Card({
  title,
  action,
  children,
  className = "",
}: {
  title: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section
      aria-label={title}
      className={`flex min-w-0 flex-col rounded-2xl border border-line bg-card p-5 ${className}`}
    >
      <header className="mb-4 flex min-h-8 items-center justify-between gap-3">
        <h2 className="font-semibold text-[15px]">{title}</h2>
        {action}
      </header>
      {children}
    </section>
  );
}

export function ErrorState({ error, retry }: { error: Error; retry: () => void }) {
  return (
    <div role="alert" className="flex flex-col items-center gap-3 px-6 py-12 text-center">
      <AlertTriangle aria-hidden className="size-6 text-warning" />
      <p className="max-w-md text-ink-2 text-sm">{error.message}</p>
      <button type="button" onClick={retry} className={buttonStyle}>
        <RotateCw aria-hidden className="size-4" /> Try again
      </button>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <p className="flex flex-1 items-center justify-center py-8 text-center text-ink-3 text-sm">
      {children}
    </p>
  );
}

export const buttonStyle =
  "inline-flex min-h-9 items-center justify-center gap-2 rounded-lg border border-line bg-raised px-3.5 font-medium text-ink text-sm hover:border-accent-soft disabled:opacity-60";

const TONES = {
  good: "bg-good/12 text-good",
  warning: "bg-warning/12 text-warning",
  critical: "bg-critical/12 text-critical",
  info: "bg-accent-soft/12 text-accent-soft",
  neutral: "bg-raised text-ink-2",
};
export type Tone = keyof typeof TONES;

export function Badge({ tone, children }: { tone: Tone; children: ReactNode }) {
  return (
    <span
      className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-0.5 font-medium text-xs ${TONES[tone]}`}
    >
      {children}
    </span>
  );
}

/** Buttons where exactly one is selected. */
export function Segmented<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-lg border border-line bg-card p-0.5">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
          className="min-h-8 rounded-md px-3 text-ink-2 text-sm hover:text-ink aria-pressed:bg-raised aria-pressed:font-medium aria-pressed:text-ink"
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}
