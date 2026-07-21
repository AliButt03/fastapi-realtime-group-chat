import type { FormEvent } from "react";

import type { LoginInput, RegisterInput } from "@/lib/types";


interface AuthPanelProps {
  busy: boolean;
  onRegister: (input: RegisterInput) => Promise<boolean>;
  onLogin: (input: LoginInput) => Promise<boolean>;
  onGoogleLogin: () => void;
}


export function AuthPanel({
  busy,
  onRegister,
  onLogin,
  onGoogleLogin,
}: AuthPanelProps) {
  async function handleRegister(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const succeeded = await onRegister({
      full_name: String(data.get("full_name")),
      email: String(data.get("email")),
      password: String(data.get("password")),
    });
    if (succeeded) form.reset();
  }

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const succeeded = await onLogin({
      email: String(data.get("email")),
      password: String(data.get("password")),
    });
    if (succeeded) form.reset();
  }

  return (
    <section className="auth-view" aria-labelledby="auth-title">
      <div className="intro-card">
        <p className="eyebrow">Phase 3 · WebSocket realtime</p>
        <h2 id="auth-title">Realtime group chat with a REST foundation.</h2>
        <p>
          Create an account, join a group, and exchange messages through the
          FastAPI REST API and receive live updates through native WebSockets.
        </p>
      </div>

      <div className="auth-grid">
        <form className="card stack" onSubmit={handleRegister}>
          <div>
            <p className="eyebrow">New account</p>
            <h2>Register</h2>
          </div>
          <label>
            Full name
            <input name="full_name" autoComplete="name" maxLength={200} required />
          </label>
          <label>
            Email
            <input name="email" type="email" autoComplete="email" required />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              autoComplete="new-password"
              minLength={8}
              required
            />
          </label>
          <button className="button button-primary" type="submit" disabled={busy}>
            Create account
          </button>
        </form>

        <form className="card stack" onSubmit={handleLogin}>
          <div>
            <p className="eyebrow">Welcome back</p>
            <h2>Log in</h2>
          </div>
          <label>
            Email
            <input name="email" type="email" autoComplete="email" required />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              required
            />
          </label>
          <button className="button button-primary" type="submit" disabled={busy}>
            Log in
          </button>
          <div className="divider"><span>or</span></div>
          <button
            className="button button-google"
            type="button"
            disabled={busy}
            onClick={onGoogleLogin}
          >
            Continue with Google
          </button>
        </form>
      </div>
    </section>
  );
}
