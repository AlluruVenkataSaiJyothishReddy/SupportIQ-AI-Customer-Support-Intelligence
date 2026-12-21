import { LogOut, Menu, X } from "lucide-react";
import { Suspense, useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router";
import { useSession } from "../auth/session";
import { words } from "../format";
import { PAGES } from "../navigation";

// A modal dialog keeps keyboard focus inside the menu and closes on Escape.
function openModal(dialog: HTMLDialogElement | null) {
  if (dialog && !dialog.open) dialog.showModal();
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { user, signOut } = useSession();
  const [error, setError] = useState(false);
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
  const page = PAGES.find((p) => p.path === pathname);
  const [menuOpen, setMenuOpen] = useState(false);
  const close = () => setMenuOpen(false);
  const title = page?.title ?? "Page not found";

  useEffect(() => {
    document.title = `${title} · SupportIQ`;
  }, [title]);

  return (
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
        <header className="mb-6 flex items-center gap-3">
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
        </header>
        <Suspense
          fallback={
            <p role="status" className="py-24 text-center text-ink-3 text-sm">
              Loading…
            </p>
          }
        >
          <Outlet />
        </Suspense>
      </main>
    </div>
  );
}
