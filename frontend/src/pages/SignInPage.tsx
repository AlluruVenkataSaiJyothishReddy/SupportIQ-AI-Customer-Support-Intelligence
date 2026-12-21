import { type FormEvent, type ReactNode, useState } from "react";
import { api } from "../api/client";
import { useSession } from "../auth/session";
import { fieldStyle } from "../components/ui";
import { MIN_PASSWORD } from "../password";

const linkStyle = "font-medium text-accent-soft underline underline-offset-2";

export function SignInPage() {
  const [signingUp, setSigningUp] = useState(false);
  return (
    <main className="grid min-h-dvh place-items-center p-6">
      {signingUp ? <SignUp onSignIn={() => setSigningUp(false)} /> : <SignIn onSignUp={() => setSigningUp(true)} />}
    </main>
  );
}

function Panel({ title, text, children }: { title: string; text: string; children: ReactNode }) {
  return (
    <div className="w-full max-w-sm rounded-2xl border border-line bg-card p-8">
      <img src="/logo.svg" alt="" className="size-10" />
      <h1 className="mt-5 font-semibold text-2xl tracking-tight">{title}</h1>
      <p className="mt-1 text-ink-2 text-sm">{text}</p>
      {children}
    </div>
  );
}

/** Runs `send` when the form is submitted, and shows why it failed. */
function Form({
  action,
  busyText,
  send,
  children,
}: {
  action: string;
  busyText: string;
  send: (form: FormData) => Promise<void>;
  children: ReactNode;
}) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await send(new FormData(event.currentTarget));
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "That did not work. Try again.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="mt-6 space-y-4">
      {children}
      {error && (
        <p role="alert" className="text-critical text-sm">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={busy}
        className="mt-2 min-h-11 w-full rounded-lg bg-accent font-semibold text-white hover:bg-accent-hover disabled:opacity-60"
      >
        {busy ? busyText : action}
      </button>
    </form>
  );
}

function SignIn({ onSignUp }: { onSignUp: () => void }) {
  const { signIn } = useSession();
  return (
    <Panel title="Sign in to SupportIQ" text="AI customer support intelligence">
      <Form
        action="Sign in"
        busyText="Signing in…"
        send={(form) => signIn(String(form.get("email")), String(form.get("password")))}
      >
        <label className="block text-sm">
          Email
          <input name="email" type="email" autoComplete="username" required className={fieldStyle} />
        </label>
        <label className="block text-sm">
          Password
          <input name="password" type="password" autoComplete="current-password" required className={fieldStyle} />
        </label>
      </Form>
      <p className="mt-5 text-center text-ink-2 text-sm">
        New here?{" "}
        <button type="button" onClick={onSignUp} className={linkStyle}>
          Create an account
        </button>
      </p>
    </Panel>
  );
}

function SignUp({ onSignIn }: { onSignIn: () => void }) {
  const [sent, setSent] = useState(false);
  const back = (
    <button type="button" onClick={onSignIn} className={linkStyle}>
      Back to sign in
    </button>
  );
  if (sent) {
    return (
      <Panel title="Request received" text="An administrator has to approve your account before you can sign in.">
        <p role="status" className="mt-4 text-ink-2 text-sm">
          No email is sent, so ask them, or try signing in later. If you already had an account, nothing about
          it has changed.
        </p>
        <p className="mt-5 text-sm">{back}</p>
      </Panel>
    );
  }
  return (
    <Panel title="Create an account" text="An administrator approves each new account.">
      <Form
        action="Create account"
        busyText="Sending…"
        send={async (form) => {
          const { again, ...body } = Object.fromEntries(form);
          if (again !== body.password) throw new Error("The two passwords do not match.");
          await api("/auth/sign-up", { method: "POST", body });
          setSent(true);
        }}
      >
        <label className="block text-sm">
          Name
          <input name="full_name" autoComplete="name" required minLength={2} maxLength={200} className={fieldStyle} />
        </label>
        <label className="block text-sm">
          Email
          <input name="email" type="email" autoComplete="username" required className={fieldStyle} />
        </label>
        <label className="block text-sm">
          Password, at least {MIN_PASSWORD} characters
          <input
            name="password"
            type="password"
            autoComplete="new-password"
            required
            minLength={MIN_PASSWORD}
            maxLength={256}
            className={fieldStyle}
          />
        </label>
        <label className="block text-sm">
          Password again
          <input name="again" type="password" autoComplete="new-password" required className={fieldStyle} />
        </label>
      </Form>
      <p className="mt-5 text-center text-ink-2 text-sm">Already have an account? {back}</p>
    </Panel>
  );
}
