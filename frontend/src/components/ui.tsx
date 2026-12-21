import { AlertTriangle, RotateCw } from "lucide-react";
import { type FormEvent, type ReactNode, useId, useState } from "react";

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

export function Loading({ children = "Loading…" }: { children?: ReactNode }) {
  return (
    <p role="status" className="py-16 text-center text-ink-3 text-sm">
      {children}
    </p>
  );
}

/** What a query shows until its data has arrived. */
export function Pending({
  query,
}: {
  query: { error: Error | null; refetch: () => unknown };
}) {
  return query.error ? (
    <ErrorState error={query.error} retry={() => void query.refetch()} />
  ) : (
    <Loading />
  );
}

export function Notice({ tone = "info", children }: { tone?: "info" | "warning"; children: ReactNode }) {
  const colours = tone === "warning" ? "border-warning/40 bg-warning/8" : "border-line bg-raised/50";
  return <div className={`rounded-xl border px-4 py-3 text-sm ${colours}`}>{children}</div>;
}

/** Lets wide tables scroll sideways inside their card, also from the keyboard. */
export function TableScroll({ label, children }: { label: string; children: ReactNode }) {
  return (
    // oxlint-disable-next-line jsx-a11y/no-noninteractive-tabindex
    <div className="relative -mx-5 overflow-x-auto px-5" tabIndex={0} role="region" aria-label={`${label}, scrollable`}>
      {children}
    </div>
  );
}

export function TableHead({ columns }: { columns: string[] }) {
  return (
    <thead>
      <tr className="text-ink-3">
        {columns.map((column) => (
          <th key={column} scope="col" className="whitespace-nowrap pr-4 pb-2 text-left font-medium last:pr-0">
            {column}
          </th>
        ))}
      </tr>
    </thead>
  );
}

export const fieldStyle =
  "mt-1.5 block min-h-10 w-full rounded-lg border border-line bg-page px-3 text-ink text-sm focus:border-accent-soft disabled:opacity-60";

export function Select({
  label,
  options,
  value,
  defaultValue,
  onChange,
  disabled,
  name,
}: {
  label: string;
  options: { value: string; label: string; disabled?: boolean }[];
  value?: string;
  defaultValue?: string;
  onChange?: (value: string) => void;
  disabled?: boolean;
  name?: string;
}) {
  return (
    <label className="block text-ink-2 text-sm">
      {label}
      <select
        name={name}
        value={value}
        defaultValue={defaultValue}
        disabled={disabled}
        onChange={onChange && ((event) => onChange(event.target.value))}
        className={fieldStyle}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value} disabled={option.disabled}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  );
}

// A modal dialog keeps keyboard focus inside it and closes on Escape.
export function openModal(dialog: HTMLDialogElement | null) {
  if (dialog && !dialog.open) dialog.showModal();
}

/** A form in a dialog. It closes when `onSubmit` succeeds, and otherwise says what went wrong. */
export function DialogForm({
  title,
  action,
  onSubmit,
  onClose,
  children,
}: {
  title: string;
  action: string;
  onSubmit: (form: FormData) => Promise<unknown>;
  onClose: () => void;
  children: ReactNode;
}) {
  const heading = useId();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSubmit(new FormData(event.currentTarget));
      onClose();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "That did not work. Try again.");
      setBusy(false);
    }
  }

  return (
    <dialog
      ref={openModal}
      aria-labelledby={heading}
      onClose={onClose}
      className="m-auto w-full max-w-lg rounded-2xl border border-line bg-card p-6 text-ink backdrop:bg-black/60"
    >
      <h2 id={heading} className="font-semibold text-lg">
        {title}
      </h2>
      <form onSubmit={submit} className="mt-4 space-y-4">
        {children}
        {error && (
          <p role="alert" className="text-critical text-sm">
            {error}
          </p>
        )}
        <div className="flex justify-end gap-3 pt-2">
          <button type="button" onClick={onClose} className={buttonStyle}>
            Cancel
          </button>
          <button type="submit" disabled={busy} className={primaryStyle}>
            {busy ? "Working…" : action}
          </button>
        </div>
      </form>
    </dialog>
  );
}

export const primaryStyle =
  "inline-flex min-h-9 items-center justify-center gap-2 whitespace-nowrap rounded-lg bg-accent px-3.5 font-medium text-sm text-white hover:bg-accent-hover disabled:opacity-60";

export const buttonStyle =
  "inline-flex min-h-9 items-center justify-center gap-2 whitespace-nowrap rounded-lg border border-line bg-raised px-3.5 font-medium text-ink text-sm hover:border-accent-soft disabled:opacity-60";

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
    <div role="group" aria-label={label} className="inline-flex flex-wrap rounded-lg border border-line bg-card p-0.5">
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
