import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ErrorNote, PageHeader } from "../components/ui";
import { useAuth } from "../context/AuthContext";

export function Login() {
  const { login } = useAuth();
  const nav = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState((useLocation().state as { notice?: string } | null)?.notice ?? "");

  async function cancelDeletion() {
    setBusy(true);
    setNote("");
    const r = await fetch("/api/v1/account/cancel-deletion-with-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    const b = await r.json().catch(() => null);
    setBusy(false);
    if (!r.ok) setError(typeof b?.detail === "string" ? b.detail : `HTTP ${r.status}`);
    else {
      setError("");
      setNote(`${b.message} You can sign in again.`);
    }
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setNote("");
    try {
      await login(email, password);
      nav("/");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-md space-y-6 py-6">
      <PageHeader eyebrow="Authentication" title="Sign in">
        Access your athlete, coach, or administrator workspace.
      </PageHeader>
      {error && <ErrorNote>{error}</ErrorNote>}
      {note && (
        <p role="status" className="rounded-card border border-lime/30 bg-lime-soft p-3 text-sm text-lime">
          {note}
        </p>
      )}
      {error.includes("scheduled for deletion") && (
        <button type="button" className="btn-secondary w-full" disabled={busy} onClick={cancelDeletion}>
          Cancel account deletion
        </button>
      )}
      <form className="card space-y-4 p-6" onSubmit={submit}>
        <label className="flex flex-col gap-1.5 font-mono text-[11px] uppercase tracking-wider text-muted">
          Email
          <input type="email" required className="obs-input" value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1.5 font-mono text-[11px] uppercase tracking-wider text-muted">
          Password
          <input type="password" required className="obs-input" value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        <button type="submit" className="btn-primary w-full" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
        <div className="flex justify-between pt-1 text-xs">
          <Link className="link" to="/register">Create account</Link>
          <Link className="text-muted hover:text-ink underline underline-offset-4" to="/forgot-password">Forgot password?</Link>
        </div>
      </form>
    </div>
  );
}
