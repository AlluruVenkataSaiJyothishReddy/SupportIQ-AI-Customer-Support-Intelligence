// These mirror the response models in backend/app/schemas.

export type Dataset = "live" | "demo";
export type Range = "30d" | "13w" | "6m" | "12m";
export type Bucket = "day" | "week" | "month";

export interface User {
  id: string;
  email: string;
  full_name: string;
  roles: string[];
  permissions: string[];
  is_demo: boolean;
}

export interface Metric {
  value: number | null;
  change: number | null;
  sample: number;
}

export interface Health {
  score: number | null;
  parts: Record<string, number | null>;
  weights: Record<string, number>;
  open_tickets: number;
  at_risk: number;
}

export interface ConversationPoint {
  start: string;
  ai: number;
  human: number;
}

export interface CategoryCount {
  category: string;
  count: number;
}

export interface AgentRow {
  name: string;
  handled: number;
  resolution_rate: number | null;
  first_reply_minutes: number | null;
  satisfaction: number | null;
}

export interface Overview {
  dataset: Dataset;
  period: { start: string; end: string; bucket: Bucket };
  satisfaction: Metric;
  ai_resolution: Metric;
  first_reply_minutes: Metric;
  backlog: number;
  backlog_high_priority: number;
  health: Health;
  conversations: ConversationPoint[];
  categories: CategoryCount[];
  ai: AgentRow;
  team: AgentRow;
  agents: AgentRow[];
  agent_names_visible: boolean;
}

export interface Ticket {
  id: string;
  reference: string;
  created_at: string;
  subject: string;
  customer: { id: string; name: string; company: string | null };
  category: string;
  priority: string;
  status: string;
  ai_involvement: string;
  is_demo: boolean;
}

export interface TicketPage {
  dataset: Dataset;
  total: number;
  items: Ticket[];
}
