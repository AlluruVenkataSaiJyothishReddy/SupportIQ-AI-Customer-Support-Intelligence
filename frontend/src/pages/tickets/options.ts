import { words } from "../../format";

const options = (...values: string[]) => values.map((value) => ({ value, label: words(value) }));

export const STATUSES = options("open", "in_progress", "waiting_on_customer", "escalated", "resolved");
export const PRIORITIES = options("low", "medium", "high", "urgent");
export const CATEGORIES = options("billing", "technical", "feature_request", "account", "other");
export const CHANNELS = options("web", "email", "chat", "voice");
