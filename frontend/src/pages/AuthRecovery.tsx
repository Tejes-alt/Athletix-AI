import { useEffect, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ErrorNote, PageHeader } from "../components/ui";

const field = "w-full rounded-md border border-line bg-transparent px-3 py-2";

export function VerifyEmail() {
  const token = useSearchParams()[0].get("token") ?? "";
  const [status, setStatus] = useState("Verifying…");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) {
      setError("Missing verification token.");
      setStatus("");
      return;
    }
    fetch("/api/v1/auth/verify-email", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
    })
      .then(async (r) => {
        const b = await r.json().catch(() => null);
        if (!r.ok) throw new Error(b?.detail ?? `HTTP ${r.status}`);
        setStatus(b?.message ?? "Email verified.");
      })
      .catch((e) => { setError((e as Error).message); setStatus(""); });
  }, [token]);

  return (
    <div className="mx-auto max-w-md space-y-4">
      <PageHeader title="Email verification" />
      {error && <ErrorNote>{error}</ErrorNote>}
      {status && <p role="status" className="card">{status}</p>}
      <Link className="link" to="/login">Go to sign in</Link>
    </div>
  );
}

export function ForgotPassword() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault(); setError(""); setMessage("");
    const r = await fetch("/api/v1/auth/forgot-password", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email }),
    });
    const b = await r.json().catch(() => null);
    if (!r.ok) setError(b?.detail ?? `HTTP ${r.status}`);
    else setMessage(b?.message ?? "If an account exists, a reset link has been sent.");
  }

  return (
    <div className="mx-auto max-w-md space-y-4">
      <PageHeader title="Forgot password">We will send a single-use reset link if the email exists.</PageHeader>
      {error && <ErrorNote>{error}</ErrorNote>}
      {message && <p role="status" className="card">{message}</p>}
      <form className="card space-y-3" onSubmit={submit}>
        <label className="block text-sm">Email
          <input type="email" required className={`${field} mt-1`} value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        <button className="btn-primary w-full" type="submit">Send reset link</button>
      </form>
    </div>
  );
}

export function ResetPassword() {
  const token = useSearchParams()[0].get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function submit(e: FormEvent) {
    e.preventDefault(); setError(""); setMessage("");
    const r = await fetch("/api/v1/auth/reset-password", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token, new_password: password, new_password_confirm: confirm }),
    });
    const b = await r.json().catch(() => null);
    if (!r.ok) setError(b?.detail ?? `HTTP ${r.status}`);
    else setMessage(b?.message ?? "Password reset successfully.");
  }

  return (
    <div className="mx-auto max-w-md space-y-4">
      <PageHeader title="Reset password" />
      {error && <ErrorNote>{error}</ErrorNote>}
      {message && <p role="status" className="card">{message} <Link className="link" to="/login">Sign in</Link></p>}
      <form className="card space-y-3" onSubmit={submit}>
        <label className="block text-sm">New password
          <input type="password" required minLength={10} className={`${field} mt-1`} value={password} onChange={(e) => setPassword(e.target.value)} />
        </label>
        <label className="block text-sm">Confirm new password
          <input type="password" required minLength={10} className={`${field} mt-1`} value={confirm} onChange={(e) => setConfirm(e.target.value)} />
        </label>
        <button className="btn-primary w-full" type="submit">Reset password</button>
      </form>
    </div>
  );
}
