"use client";

import { useActionState } from "react";
import { loginAction } from "./actions";

export function LoginForm({ next }: { next: string }) {
  const [state, action, pending] = useActionState(loginAction, null);
  return (
    <form action={action} className="flex flex-col gap-3">
      <input type="hidden" name="next" value={next} />
      <label className="text-sm text-ink-2" htmlFor="password">
        Password
      </label>
      <input
        id="password"
        name="password"
        type="password"
        autoComplete="current-password"
        autoFocus
        required
        className="card px-3 py-2 text-sm text-ink-1"
      />
      {state?.error && (
        <p className="text-sm" style={{ color: "var(--status-critical)" }} role="alert">
          {state.error}
        </p>
      )}
      <button
        type="submit"
        disabled={pending}
        className="px-3 py-2 text-sm rounded-md text-white disabled:opacity-40"
        style={{ background: "#2a78d6" }}
      >
        {pending ? "Signing in…" : "Sign in"}
      </button>
    </form>
  );
}
