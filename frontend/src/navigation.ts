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
  { path: "/tickets", title: "Tickets & Cases", icon: Ticket },
  { path: "/chat", title: "AI Chatbot & Voice", icon: MessageSquareText },
  { path: "/sentiment", title: "Sentiment Analysis", icon: Smile },
  {
    path: "/knowledge",
    title: "Knowledge Base",
    icon: BookOpen,
    planned: "document upload, processing and search",
  },
  { path: "/agents", title: "Agent Performance", icon: TrendingUp },
  { path: "/reports", title: "Reports", icon: ChartNoAxesColumn },
  { path: "/settings", title: "Settings", icon: Settings },
];

/** Pages such as /tickets/123 belong to the menu item above them. */
export function findPage(pathname: string): Page | undefined {
  return PAGES.find((p) => p.path === pathname || (p.path !== "/" && pathname.startsWith(`${p.path}/`)));
}

/** Pages that show either live or demo data. A single ticket labels itself instead. */
export function showsDataset(pathname: string): boolean {
  return ["/", "/tickets", "/tickets/approvals", "/chat", "/sentiment", "/agents", "/reports"].includes(pathname);
}
