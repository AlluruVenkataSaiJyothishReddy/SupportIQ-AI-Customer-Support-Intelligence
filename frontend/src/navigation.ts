import {
  BookOpen,
  ChartNoAxesColumn,
  LayoutDashboard,
  type LucideIcon,
  MessageSquareText,
  Settings,
  Smile,
  Ticket,
  TrendingUp,
} from "lucide-react";

export interface Page {
  path: string;
  title: string;
  icon: LucideIcon;
  /** Set while the page is not built. */
  planned?: string;
}

export const PAGES: Page[] = [
  { path: "/", title: "Overview", icon: LayoutDashboard },
  {
    path: "/tickets",
    title: "Tickets & Cases",
    icon: Ticket,
    planned: "search, filters, ticket details, assignment, escalation and approvals",
  },
  {
    path: "/chat",
    title: "AI Chatbot & Voice",
    icon: MessageSquareText,
    planned: "a customer chatbot with cited answers, voice input and handover to an agent",
  },
  {
    path: "/sentiment",
    title: "Sentiment Analysis",
    icon: Smile,
    planned: "sentiment and intent trends, and customers at risk",
  },
  {
    path: "/knowledge",
    title: "Knowledge Base",
    icon: BookOpen,
    planned: "document upload, processing and search",
  },
  {
    path: "/agents",
    title: "Agent Performance",
    icon: TrendingUp,
    planned: "productivity, response times and satisfaction by agent",
  },
  {
    path: "/reports",
    title: "Reports",
    icon: ChartNoAxesColumn,
    planned: "ticket, satisfaction and AI reports with export",
  },
  {
    path: "/settings",
    title: "Settings",
    icon: Settings,
    planned: "your profile, roles, AI and integration settings, and audit logs",
  },
];
