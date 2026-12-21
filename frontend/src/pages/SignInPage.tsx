import { type FormEvent, useState } from "react";
import { useSession } from "../auth/session";

const field =
  "mt-1.5 block min-h-11 w-full rounded-lg border border-line bg-page px-3 text-ink focus:border-accent-soft";

export function SignInPage() {
  const { signIn } = useSession();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    try {
      await signIn(String(form.get("email")), String(form.get("password")));
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Sign-in failed. Try again.");
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-dvh place-items-center p-6">
      <form onSubmit={submit} className="w-full max-w-sm rounded-2xl border border-line bg-card p-8">
        <img src="/logo.svg" alt="" className="size-10" />
        <h1 className="mt-5 font-semibold text-2xl tracking-tight">Sign in to SupportIQ</h1>
        <p className="mt-1 text-ink-2 text-sm">AI customer support intelligence</p>
        <label className="mt-6 block text-sm">
          Email
          <input name="email" type="email" autoComplete="username" required className={field} />
        </label>
        <label className="mt-4 block text-sm">
          Password
          <input name="password" type="password" autoComplete="current-password" required className={field} />
        </label>
        {error && (
          <p role="alert" className="mt-4 text-critical text-sm">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={busy}
          className="mt-6 min-h-11 w-full rounded-lg bg-accent font-semibold text-white hover:bg-accent-hover disabled:opacity-60"
        >
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
    </main>
  );
}
