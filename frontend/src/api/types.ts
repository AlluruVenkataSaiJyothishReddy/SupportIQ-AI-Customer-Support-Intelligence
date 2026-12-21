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
  resolved: number;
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

export interface Customer {
  id: string;
  name: string;
  company: string | null;
}

export interface Person {
  id: string;
  full_name: string;
}

export interface Ticket {
  id: string;
  reference: string;
  created_at: string;
  subject: string;
  customer: Customer;
  assignee: Person | null;
  category: string;
  priority: string;
  status: string;
  sentiment: string | null;
  ai_involvement: string;
  is_demo: boolean;
}

export interface TicketPage {
  total: number;
  items: Ticket[];
}

export interface Citation {
  number: number;
  title: string;
  heading: string | null;
  page: number | null;
  excerpt: string;
}

export interface SearchResult extends Citation {
  similarity: number;
}

export interface Passage {
  position: number;
  heading: string | null;
  page: number | null;
  content: string;
}

export interface KnowledgeDocument {
  id: string;
  title: string;
  filename: string;
  size_bytes: number;
  status: string;
  status_reason: string | null;
  security_state: string;
  created_at: string;
  passages: number;
}

export interface Suggestion {
  category: string;
  priority: string;
  sentiment: string;
  reason: string;
}

export interface Draft {
  text: string | null;
  citations: Citation[];
}

export interface Evaluation {
  kind: string;
  status: string;
  status_reason: string | null;
  model: string;
  sample_count: number;
  scores: Record<string, number> | null;
  created_at: string;
}

export interface Message {
  id: string;
  created_at: string;
  sender: string;
  author: string;
  body: string;
  sentiment: string | null;
  citations: Citation[];
}

export interface TicketEvent {
  occurred_at: string;
  actor: string;
  event: string;
  detail: Record<string, string | null>;
}

export interface TicketDetail extends Ticket {
  description: string;
  channel: string;
  order_reference: string | null;
  customer_email: string;
  first_response_at: string | null;
  resolved_at: string | null;
  resolved_by: string | null;
  csat_score: number | null;
  events: TicketEvent[];
  messages: Message[];
}

export interface Order {
  mode: string;
  is_real: boolean;
  reference: string;
  status: string;
  total: string;
  refundable: string;
  currency: string;
  can_cancel: boolean;
}

export interface Operation {
  id: string;
  mode: string;
  status: string;
  provider_reference: string | null;
  detail: string | null;
}

export interface Approval {
  id: string;
  ticket_id: string;
  action: string;
  mode: string;
  arguments: { order_reference: string; reason: string; amount?: string; currency?: string };
  status: string;
  created_at: string;
  expires_at: string;
  proposed_by_ai: boolean;
  decided_at: string | null;
  decision_note: string | null;
  operation: Operation | null;
  ticket_reference: string;
  ticket_subject: string;
  customer_name: string;
  is_demo: boolean;
  requested_by_name: string;
  reviewer_name: string | null;
  cannot_decide: string | null;
}

export interface ApprovalFigures {
  waiting: number;
  waiting_for_you: number;
  unsettled: number;
  requested: number;
  requested_by_ai: number;
  approved: number;
  rejected: number;
  expired: number;
  median_decision_minutes: number | null;
  refunds: { mode: string; currency: string; count: number; amount: string }[];
}

export interface Conversation {
  id: string;
  created_at: string;
  customer: Customer;
  channel: string;
  handled_by: string;
  ticket_id: string | null;
  ticket_reference: string | null;
  preview: string;
  is_demo: boolean;
}

export interface ConversationPage {
  total: number;
  items: Conversation[];
}

export interface ConversationDetail extends Conversation {
  messages: Message[];
}

export interface AgentReport {
  ai: AgentRow;
  team: AgentRow;
  agents: AgentRow[];
  agent_names_visible: boolean;
}

export interface Moods {
  positive: number;
  neutral: number;
  negative: number;
}

export interface SentimentReport {
  period: { start: string; end: string; bucket: Bucket };
  assessed: number;
  not_assessed: number;
  points: (Moods & { start: string })[];
  categories: (Moods & { category: string })[];
  intents: CategoryCount[];
  risk_customers: (Customer & {
    open_tickets: number;
    negative_tickets: number;
    urgent_open: number;
    escalated_open: number;
  })[];
}

export interface Report {
  columns: string[];
  rows: (string | number | null)[][];
  total: number;
}

export interface ManagedUser {
  id: string;
  email: string;
  full_name: string;
  roles: string[];
  is_active: boolean;
  awaiting_approval: boolean;
  is_demo: boolean;
  created_at: string;
}

export interface SystemStatus {
  operations_mode: string;
  ai_configured: boolean;
  chat_model: string;
  security_model: string;
  ai_requests_per_minute: number;
  security_timeout_seconds: number;
  reviewer_refund_limit: string;
  max_refund_amount: string;
  approval_ttl_minutes: number;
  session_minutes: number;
  session_max_hours: number;
  max_failed_logins: number;
  lockout_minutes: number;
}

export interface SecurityEvent {
  id: string;
  created_at: string;
  state: string;
  reason: string;
  source: string;
  text_length: number;
}

export interface AuditEntry {
  id: number;
  occurred_at: string;
  actor_name: string | null;
  event: string;
  outcome: string;
  target_type: string | null;
  target_id: string | null;
  detail: Record<string, unknown>;
}
