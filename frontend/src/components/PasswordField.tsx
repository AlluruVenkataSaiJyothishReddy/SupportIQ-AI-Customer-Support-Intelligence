import { Eye, EyeOff } from "lucide-react";
import { useId, useState } from "react";
import { MIN_PASSWORD } from "../password";
import { fieldStyle } from "./ui";

/** A password box with a button to show what was typed. It starts hidden every time. */
export function PasswordField({
  name,
  label,
  isNew = false,
  hasRules = false,
  className = "",
}: {
  name: string;
  label: string;
  /** For choosing a password, so the browser offers to make one instead of filling in the old one. */
  isNew?: boolean;
  /** Applies the length limits. */
  hasRules?: boolean;
  className?: string;
}) {
  const id = useId();
  const [shown, setShown] = useState(false);
  const action = shown ? "Hide password" : "Show password";
  const Icon = shown ? EyeOff : Eye;
  return (
    <div className={`text-sm ${className}`}>
      <label htmlFor={id}>{hasRules ? `${label}, at least ${MIN_PASSWORD} characters` : label}</label>
      <div className="relative">
        <input
          id={id}
          name={name}
          type={shown ? "text" : "password"}
          autoComplete={isNew ? "new-password" : "current-password"}
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          required
          minLength={hasRules ? MIN_PASSWORD : undefined}
          maxLength={256}
          className={`${fieldStyle} pr-12`}
        />
        <button
          type="button"
          aria-controls={id}
          aria-label={action}
          title={action}
          onClick={() => setShown(!shown)}
          className="absolute inset-y-0 right-0 rounded-r-lg px-3 text-accent-soft hover:text-ink"
        >
          <Icon aria-hidden className="size-4" />
        </button>
      </div>
    </div>
  );
}
