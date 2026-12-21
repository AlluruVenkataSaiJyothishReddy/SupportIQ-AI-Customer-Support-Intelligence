import { FlaskConical, LogOut, Menu, X } from "lucide-react";
import { Suspense, useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router";
import { useWaitingForYou } from "../approvals";
import { useSignUps } from "../users";
import { useSession } from "../auth/session";
import { DatasetProvider, DatasetSwitch, useDataset } from "../dataset";
import { words } from "../format";
import { findPage, PAGES, showsDataset } from "../navigation";
import { CountBadge } from "./CountBadge";
import { Loading, openModal } from "./ui";

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { user, signOut } = useSession();
  const [error, setError] = useState(false);
  const waiting = useWaitingForYou();
  const signUps = useSignUps().length;
  return (
    <div className="flex h-full flex-col bg-sidebar p-4">
      <div className="flex items-center gap-2.5 px-2 py-2">
        <img src="/logo.svg" alt="" className="size-8" />
        <span className="font-semibold text-lg tracking-tight">SupportIQ</span>
      </div>
      <nav aria-label="Main" className="mt-6 flex-1 space-y-1 overflow-y-auto">
        {PAGES.map(({ path, title, icon: Icon }) => (
          <NavLink
            key={path}
            to={path}
            end={path === "/"}
            onClick={onNavigate}
            className="flex min-h-10 items-center gap-3 rounded-lg px-3 text-ink-2 text-sm hover:bg-raised hover:text-ink aria-[current=page]:bg-raised aria-[current=page]:font-medium aria-[current=page]:text-ink"
          >
            <Icon aria-hidden className="size-[18px] shrink-0" />
            {title}
            {path === "/tickets" && <CountBadge value={waiting} meaning="waiting for your decision" />}
            {path === "/settings" && <CountBadge value={signUps} meaning="waiting for an account" />}
          </NavLink>
        ))}
      </nav>
      <div className="mt-4 border-line border-t pt-4">
        <div className="flex items-center justify-between gap-2 px-2">
          <div className="min-w-0">
            <p className="truncate font-medium text-sm">{user?.full_name}</p>
            <p className="truncate text-ink-3 text-xs">{user?.roles.map(words).join(", ")}</p>
          </div>
          <button
            type="button"
            aria-label="Sign out"
            title="Sign out"
            onClick={() => signOut().catch(() => setError(true))}
            className="grid size-9 shrink-0 place-items-center rounded-lg text-ink-2 hover:bg-raised hover:text-ink"
          >
            <LogOut aria-hidden className="size-[18px]" />
          </button>
        </div>
        {error && (
          <p role="alert" className="mt-2 px-2 text-critical text-xs">
            Sign-out failed, so you are still signed in. Try again.
          </p>
        )}
      </div>
    </div>
  );
}

export function Layout() {
  const { pathname } = useLocation();
  const page = findPage(pathname);
  const dataPage = showsDataset(pathname);
  const [menuOpen, setMenuOpen] = useState(false);
  const close = () => setMenuOpen(false);
  const title = page?.title ?? "Page not found";

  useEffect(() => {
    document.title = `${title} · SupportIQ`;
  }, [title]);

  return (
    <DatasetProvider>
    <div className="lg:grid lg:grid-cols-[15.5rem_minmax(0,1fr)]">
      <aside className="sticky top-0 hidden h-dvh lg:block">
        <Sidebar />
      </aside>
      {menuOpen && (
      <dialog
        ref={openModal}
        aria-label="Menu"
        onClick={(event) => event.target === event.currentTarget && close()}
        onClose={close}
        className="m-0 h-dvh max-h-none w-72 max-w-[85vw] bg-sidebar text-ink backdrop:bg-black/60"
      >
        <button
          type="button"
          aria-label="Close menu"
          onClick={close}
          className="absolute top-5 right-3 grid size-9 place-items-center rounded-lg text-ink-2 hover:bg-raised"
        >
          <X aria-hidden className="size-5" />
        </button>
        <Sidebar onNavigate={close} />
      </dialog>
      )}
      <main className="min-w-0 px-4 py-5 sm:px-7 sm:py-6">
        <header className="mb-6 flex flex-wrap items-center gap-3">
          <button
            type="button"
            aria-label="Open menu"
            onClick={() => setMenuOpen(true)}
            className="grid size-10 place-items-center rounded-lg border border-line bg-card lg:hidden"
          >
            <Menu aria-hidden className="size-5" />
          </button>
          <div>
            <h1 className="font-semibold text-2xl tracking-tight">{title}</h1>
            {pathname === "/" && (
              <p className="text-ink-2 text-sm">AI-powered customer operations suite</p>
            )}
          </div>
          {dataPage && <DatasetSwitch className="ml-auto" />}
        </header>
        <Suspense fallback={<Loading />}>
          {dataPage && <DemoNotice />}
          <Outlet />
        </Suspense>
      </main>
    </div>
    </DatasetProvider>
  );
}

function DemoNotice() {
  const { dataset } = useDataset();
  if (dataset !== "demo") return null;
  return (
    <p className="mb-5 flex items-start gap-2.5 rounded-xl border border-warning/40 bg-warning/8 px-4 py-3 text-sm">
      <FlaskConical aria-hidden className="mt-0.5 size-4 shrink-0 text-warning" />
      <span>
        <strong className="font-semibold">Demo data.</strong> Every customer, agent and number on
        this page is invented. None of it measures real support or AI performance.
      </span>
    </p>
  );
}
