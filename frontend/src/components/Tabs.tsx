import type { ReactNode } from "react";
import { NavLink } from "react-router";

export function Tabs({ label, tabs }: { label: string; tabs: { to: string; title: string; badge?: ReactNode }[] }) {
  return (
    <nav aria-label={label} className="mb-5 flex flex-wrap gap-x-6 border-line border-b">
      {tabs.map((tab) => (
        <NavLink
          key={tab.to}
          to={tab.to}
          end
          className="-mb-px flex items-center gap-2 border-transparent border-b-2 py-2.5 text-ink-2 text-sm hover:text-ink aria-[current=page]:border-accent-soft aria-[current=page]:font-medium aria-[current=page]:text-ink"
        >
          {tab.title}
          {tab.badge}
        </NavLink>
      ))}
    </nav>
  );
}
