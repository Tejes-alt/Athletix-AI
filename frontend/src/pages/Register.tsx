import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Activity, KeyRound, Shield, Users } from "lucide-react";
import { ErrorNote, PageHeader } from "../components/ui";

type AccountRole = "athlete" | "coach" | "admin";

const ROLE_CARDS: {
  id: AccountRole;
  title: string;
  description: string;
  icon: typeof Activity;
  badge?: string;
}[] = [
  {
    id: "athlete",
    title: "Athlete",
    description: "Personal dashboard, training plans, video uploads, Digital Twin, recovery & goals.",
    icon: Activity,
  },
  {
    id: "coach",
    title: "Coach",
    description: "Manage assigned athletes, training programs, assessments & coaching feedback.",
    icon: Users,
  },
  {
    id: "admin",
    title: "Admin",
    description: "Platform administration, user & role management, Knowledge Base & audit logs.",
    icon: Shield,
    badge: "Token required",
  },
];

export function Register() {
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    username: "",
    password: "",
    password_confirm: "",
    role: "athlete" as AccountRole,
    admin_verification_token: "",
    accepted_terms: false,
  });
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [createdRole, setCreatedRole] = useState<AccountRole | null>(null);
  const [busy, setBusy] = useState(false);

  const selectRole = (role: AccountRole) => {
    setError("");
    setForm((prev) => ({
      ...prev,
      role,
      admin_verification_token: role === "admin" ? prev.admin_verification_token : "",
    }));
  };

  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setSuccess("");
    setCreatedRole(null);

    if (form.role === "admin" && !form.admin_verification_token.trim()) {
      setError("Admin Verification Token is required to create an administrator account.");
      return;
    }

    setBusy(true);
    try {
      const payload: Record<string, unknown> = {
        full_name: form.full_name,
        email: form.email,
        username: form.username.trim() || undefined,
        password: form.password,
        password_confirm: form.password_confirm,
        role: form.role,
        accepted_terms: form.accepted_terms,
      };
      if (form.role === "admin") {
        payload.admin_verification_token = form.admin_verification_token.trim();
      }

      const r = await fetch("/api/v1/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const body = await r.json().catch(() => null);
      if (!r.ok) {
        const msg =
          typeof body?.detail === "string"
            ? body.detail
            : Array.isArray(body?.detail) && body.detail[0]?.msg
              ? String(body.detail[0].msg)
              : `HTTP ${r.status}`;
        throw new Error(msg);
      }
      setCreatedRole(form.role);
      setSuccess(body?.message ?? "Account created. Please verify your email.");
      setForm((prev) => ({ ...prev, admin_verification_token: "", password: "", password_confirm: "" }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed");
    } finally {
      setBusy(false);
    }
  }

  const nextPath =
    createdRole === "admin" ? "/admin" : createdRole === "coach" ? "/coach-dashboard" : "/";

  return (
    <div className="mx-auto max-w-xl space-y-6 py-4">
      <PageHeader eyebrow="Onboarding" title="Create account">
        Choose your ATHLETIX AI account role below to get started.
      </PageHeader>
      {error && <ErrorNote>{error}</ErrorNote>}
      {success && (
        <p role="status" className="rounded-card border border-lime/30 bg-lime-soft p-3.5 text-sm text-lime">
          {success}{" "}
          <Link className="link" to="/login" state={{ from: nextPath }}>
            Sign in to continue
          </Link>
        </p>
      )}
      <form className="card space-y-4 p-6" onSubmit={submit}>
        <fieldset className="space-y-2">
          <legend className="font-mono text-[11px] uppercase tracking-wider text-muted">
            Select Account Role
          </legend>
          <div className="grid gap-2.5 sm:grid-cols-3" role="radiogroup" aria-label="Account role">
            {ROLE_CARDS.map(({ id, title, description, icon: Icon, badge }) => {
              const selected = form.role === id;
              return (
                <button
                  key={id}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  onClick={() => selectRole(id)}
                  className={`flex flex-col items-start gap-2 rounded-xl border p-3.5 text-left transition-[border-color,background-color] duration-150 ${
                    selected
                      ? "border-lime bg-lime-soft/60 text-ink shadow-[0_8px_24px_-12px_rgba(198,243,106,0.35)]"
                      : "border-line bg-obsidian/50 text-muted hover:border-edge hover:text-ink"
                  }`}
                >
                  <div className="flex w-full items-center justify-between gap-2">
                    <span
                      className={`inline-flex h-8 w-8 items-center justify-center rounded-lg border ${
                        selected ? "border-lime/40 bg-lime/15 text-lime" : "border-line bg-surface text-muted"
                      }`}
                    >
                      <Icon size={15} aria-hidden="true" />
                    </span>
                    {badge && (
                      <span className="rounded border border-warn/30 bg-warn/10 px-1.5 py-0.5 font-mono text-[9.5px] font-medium uppercase tracking-wide text-warn whitespace-nowrap">
                        {badge}
                      </span>
                    )}
                  </div>
                  <div>
                    <p className={`font-display text-sm font-semibold ${selected ? "text-lime" : "text-ink"}`}>
                      {title}
                    </p>
                    <p className="mt-0.5 text-[11.5px] leading-snug text-muted">{description}</p>
                  </div>
                </button>
              );
            })}
          </div>
        </fieldset>

        {form.role === "admin" && (
          <label className="flex flex-col gap-1.5 rounded-xl border border-warn/30 bg-warn/5 p-3.5 font-mono text-[11px] uppercase tracking-wider text-warn">
            <span className="flex items-center gap-1.5">
              <KeyRound size={13} aria-hidden="true" />
              Admin Verification Token
            </span>
            <input
              type="password"
              required
              autoComplete="off"
              placeholder="Enter server-configured Admin Verification Token"
              className="obs-input normal-case text-sm text-ink"
              value={form.admin_verification_token}
              onChange={(e) => setForm({ ...form, admin_verification_token: e.target.value })}
            />
            <span className="font-sans text-[11.5px] normal-case tracking-normal text-muted">
              This token is required to create an administrator account and is verified securely on the backend.
            </span>
          </label>
        )}

        <div className="grid gap-3.5 sm:grid-cols-2">
          <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted">
            Full name
            <input type="text" required className="obs-input normal-case text-sm text-ink" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          </label>
          <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted">
            Email
            <input type="email" required className="obs-input normal-case text-sm text-ink" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </label>
          <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted sm:col-span-2">
            Username (optional)
            <input type="text" className="obs-input normal-case text-sm text-ink" value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} />
          </label>
          <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted">
            Password (min 10 chars)
            <input type="password" required minLength={10} className="obs-input normal-case text-sm text-ink" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          </label>
          <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted">
            Confirm password
            <input type="password" required minLength={10} className="obs-input normal-case text-sm text-ink" value={form.password_confirm} onChange={(e) => setForm({ ...form, password_confirm: e.target.value })} />
          </label>
        </div>

        <label className="flex items-center gap-2.5 pt-1 text-xs text-slate-300 cursor-pointer">
          <input type="checkbox" className="h-4 w-4 min-h-0 accent-lime" checked={form.accepted_terms} onChange={(e) => setForm({ ...form, accepted_terms: e.target.checked })} />
          I accept the terms and privacy policy.
        </label>

        <button type="submit" className="btn-primary w-full" disabled={busy || !form.accepted_terms}>
          {busy ? "Creating account…" : `Create ${ROLE_CARDS.find((c) => c.id === form.role)?.title} Account`}
        </button>

        <p className="text-center text-xs text-muted">
          Already have an account? <Link className="link" to="/login">Sign in</Link>
        </p>
      </form>
    </div>
  );
}
