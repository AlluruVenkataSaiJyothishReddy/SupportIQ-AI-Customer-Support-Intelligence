import type { Bucket } from "./api/types";

export const NO_DATA = "–";

const whole = new Intl.NumberFormat("en-US");

export const count = (value: number) => whole.format(value);

export const percent = (value: number | null) =>
  value === null ? NO_DATA : `${Math.round(value)}%`;

export function duration(minutes: number | null): string {
  if (minutes === null) return NO_DATA;
  if (minutes < 1) return `${Math.round(minutes * 60)}s`;
  if (minutes < 60) return `${Number(minutes.toFixed(1))}m`;
  if (minutes < 60 * 24) return `${Number((minutes / 60).toFixed(1))}h`;
  return `${Number((minutes / 60 / 24).toFixed(1))}d`;
}

/** "feature_request" -> "Feature request" */
export function words(value: string): string {
  const text = value.replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** The year is added only when it is not this year. */
export function shortDate(iso: string): string {
  const date = new Date(iso);
  const thisYear = date.getFullYear() === new Date().getFullYear();
  return date.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    ...(!thisYear && { year: "numeric" }),
  });
}

/** Label for a chart period. Buckets are whole UTC days, so format them in UTC. */
export function bucketLabel(start: string, bucket: Bucket, long = false): string {
  const date = new Date(`${start}T00:00:00Z`);
  const format = (options: Intl.DateTimeFormatOptions) =>
    date.toLocaleDateString("en-GB", { ...options, timeZone: "UTC" });
  if (bucket === "month") return format({ month: long ? "long" : "short", ...(long && { year: "numeric" }) });
  const day = format({ day: "numeric", month: "short", ...(long && { year: "numeric" }) });
  return long && bucket === "week" ? `Week of ${day}` : day;
}

export function dateTime(iso: string): string {
  const time = new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  return `${shortDate(iso)}, ${time}`;
}

export function money(amount: string | number, currency = "USD"): string {
  return Number(amount).toLocaleString("en-US", { style: "currency", currency });
}
