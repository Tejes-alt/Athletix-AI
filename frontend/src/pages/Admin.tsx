import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  Database,
  FlaskConical,
  Link2,
  RefreshCw,
  Shield,
  Trash2,
  UserPlus,
  Users,
} from "lucide-react";
import { AuthGate, Badge, Empty, ErrorNote, KpiCard, Loading, PageHeader, Tabs } from "../components/ui";
import { useAuth } from "../context/AuthContext";

type AdminStats = {
  total_users: number;
  active_users: number;
  suspended_users: number;
  athletes: number;
  coaches: number;
  admins: number;
  active_relationships: number;
  pending_invitations: number;
  audit_events: number;
};

type AdminUser = {
  id: string;
  full_name: string;
  email: string;
  username?: string | null;
  role: "athlete" | "coach" | "admin";
  status: string;
  email_verified?: boolean;
  created_at?: string;
};

type Relationship = {
  relationship_id: string;
  coach_id: string;
  coach_name: string;
  coach_email: string;
  athlete_id: string;
  athlete_name: string;
  athlete_email: string;
  status: string;
  created_at?: string;
};

type AuditEvent = {
  event_type: string;
  user_id?: string | null;
  actor_id?: string | null;
  details?: Record<string, unknown>;
  created_at?: string;
};

type HealthPayload = {
  status?: string;
  overall?: string;
  services?: Record<string, unknown>;
};

type TabId = "users" | "create" | "assignments" | "audit" | "system";

export function Admin() {
  const { user, loading: authLoading, authFetch } = useAuth();
  const isAdmin = user?.role === "admin";

  const [tab, setTab] = useState<TabId>("users");
  const [stats, setStats] = useState<AdminStats | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [rels, setRels] = useState<Relationship[]>([]);
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [health, setHealth] = useState<HealthPayload | null>(null);

  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [eventFilter, setEventFilter] = useState("");

  const [newUser, setNewUser] = useState({
    full_name: "",
    email: "",
    username: "",
    password: "",
    role: "athlete" as "athlete" | "coach" | "admin",
    email_verified: true,
  });
  const [assignForm, setAssignForm] = useState({
    coach_id: "",
    athlete_id: "",
    grant_consent: false,
    reason: "",
  });

  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState("");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  const load = useCallback(async () => {
    if (!isAdmin) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const uQs = new URLSearchParams({ limit: "200" });
      if (roleFilter) uQs.set("role", roleFilter);
      if (statusFilter) uQs.set("status", statusFilter);
      if (search.trim()) uQs.set("q", search.trim());

      const eQs = new URLSearchParams({ limit: "100" });
      if (eventFilter) eQs.set("event_type", eventFilter);

      const [stRes, uRes, rRes, eRes, hRes] = await Promise.all([
        authFetch("/api/v1/admin/stats"),
        authFetch(`/api/v1/admin/users?${uQs.toString()}`),
        authFetch("/api/v1/admin/relationships?limit=100"),
        authFetch(`/api/v1/admin/audit-events?${eQs.toString()}`),
        fetch("/health").catch(() => null),
      ]);
      if (!uRes.ok) throw new Error(`Failed to load users (HTTP ${uRes.status})`);
      if (!eRes.ok) throw new Error(`Failed to load audit events (HTTP ${eRes.status})`);

      if (stRes.ok) setStats(await stRes.json());
      const uData = await uRes.json();
      setUsers(Array.isArray(uData?.items) ? uData.items : []);
      if (rRes.ok) {
        const rData = await rRes.json();
        setRels(Array.isArray(rData?.items) ? rData.items : []);
      }
      const eData = await eRes.json();
      setEvents(Array.isArray(eData?.items) ? eData.items : []);
      if (hRes && hRes.ok) setHealth(await hRes.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load admin console");
    } finally {
      setLoading(false);
    }
  }, [isAdmin, authFetch, roleFilter, statusFilter, search, eventFilter]);

  useEffect(() => {
    if (!authLoading) load();
  }, [authLoading, load]);

  if (authLoading || loading) return <Loading>Loading administration console…</Loading>;
  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Platform Control" title="Administration">
          Manage platform users, role assignments, coach-athlete relationships, and security audit events.
        </PageHeader>
        <AuthGate title="Administrator sign-in required" description="Sign in with an administrator account to access platform controls." />
      </div>
    );
  }
  if (!isAdmin) return <ErrorNote>Administrator access required.</ErrorNote>;

  async function setStatus(userId: string, status: "active" | "suspended") {
    setBusyId(userId);
    setError("");
    setNote("");
    try {
      const r = await authFetch(`/api/v1/admin/users/${encodeURIComponent(userId)}/status`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status }),
      });
      const b = await r.json().catch(() => null);
      if (!r.ok) setError(typeof b?.detail === "string" ? b.detail : `HTTP ${r.status}`);
      else {
        setNote(`User status set to ${status}.`);
        await load();
      }
    } finally {
      setBusyId("");
    }
  }

  async function setRole(userId: string, role: "athlete" | "coach" | "admin") {
    setBusyId(userId);
    setError("");
    setNote("");
    try {
      const r = await authFetch(`/api/v1/admin/users/${encodeURIComponent(userId)}/role`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ role }),
      });
      const b = await r.json().catch(() => null);
      if (!r.ok) setError(typeof b?.detail === "string" ? b.detail : `HTTP ${r.status}`);
      else {
        setNote(`User role updated to ${role}.`);
        await load();
      }
    } finally {
      setBusyId("");
    }
  }

  async function createUser(e: FormEvent) {
    e.preventDefault();
    setBusyId("create");
    setError("");
    setNote("");
    try {
      const r = await authFetch("/api/v1/admin/users", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...newUser,
          username: newUser.username.trim() || undefined,
        }),
      });
      const b = await r.json().catch(() => null);
      if (!r.ok) setError(typeof b?.detail === "string" ? b.detail : `HTTP ${r.status}`);
      else {
        setNote(`Created ${b.role} account for ${b.email}.`);
        setNewUser({ full_name: "", email: "", username: "", password: "", role: "athlete", email_verified: true });
        setTab("users");
        await load();
      }
    } finally {
      setBusyId("");
    }
  }

  async function assignCoach(e: FormEvent) {
    e.preventDefault();
    if (!assignForm.coach_id || !assignForm.athlete_id) return;
    setBusyId("assign");
    setError("");
    setNote("");
    try {
      const r = await authFetch("/api/v1/admin/relationships", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(assignForm),
      });
      const b = await r.json().catch(() => null);
      if (!r.ok) setError(typeof b?.detail === "string" ? b.detail : `HTTP ${r.status}`);
      else {
        setNote(b?.already_assigned ? "Coach is already assigned to this athlete." : "Coach assigned to athlete.");
        setAssignForm({ coach_id: "", athlete_id: "", grant_consent: false, reason: "" });
        await load();
      }
    } finally {
      setBusyId("");
    }
  }

  async function revokeRel(relId: string) {
    if (!window.confirm("Revoke this coach-athlete assignment?")) return;
    setBusyId(relId);
    setError("");
    setNote("");
    try {
      const r = await authFetch(`/api/v1/admin/relationships/${encodeURIComponent(relId)}`, { method: "DELETE" });
      const b = await r.json().catch(() => null);
      if (!r.ok) setError(typeof b?.detail === "string" ? b.detail : `HTTP ${r.status}`);
      else {
        setNote("Coach-athlete assignment revoked.");
        await load();
      }
    } finally {
      setBusyId("");
    }
  }

  const coachChoices = users.filter((u) => (u.role === "coach" || u.role === "admin") && u.status === "active");
  const athleteChoices = users.filter((u) => u.role === "athlete" && u.status === "active");

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Platform Control"
        title="Administration"
        actions={
          <>
            <button type="button" className="btn-secondary text-xs" onClick={load}>
              <RefreshCw size={14} aria-hidden="true" />
              Refresh
            </button>
            <Link to="/knowledge" className="btn-secondary text-xs">
              <Database size={14} aria-hidden="true" />
              Knowledge Base
            </Link>
            <Link to="/research" className="btn-secondary text-xs">
              <FlaskConical size={14} aria-hidden="true" />
              Research Lab
            </Link>
          </>
        }
      >
        Manage users, RBAC roles, coach-athlete assignments, platform health, and security audit logs.
      </PageHeader>

      {error && <ErrorNote onRetry={load}>{error}</ErrorNote>}
      {note && <p role="status" className="rounded-card border border-lime/30 bg-lime-soft px-4 py-2.5 text-sm text-lime">{note}</p>}

      {/* KPI Summary Strip */}
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5" aria-label="Platform account metrics">
        <KpiCard label="Total Users" value={stats?.total_users ?? users.length} icon={Users} accent="lime" />
        <KpiCard label="Athletes" value={stats?.athletes ?? users.filter((u) => u.role === "athlete").length} icon={Activity} accent="cyan" />
        <KpiCard label="Coaches" value={stats?.coaches ?? users.filter((u) => u.role === "coach").length} icon={Shield} accent="lime" />
        <KpiCard label="Admins" value={stats?.admins ?? users.filter((u) => u.role === "admin").length} icon={Shield} accent="cyan" />
        <KpiCard label="Active Assignments" value={stats?.active_relationships ?? rels.filter((r) => r.status === "active").length} icon={Link2} accent="lime" />
      </section>

      <Tabs<TabId>
        label="Administration sections"
        tabs={[
          ["users", `Users (${users.length})`],
          ["create", "Create Account"],
          ["assignments", `Coach Assignments (${rels.length})`],
          ["audit", `Audit Logs (${events.length})`],
          ["system", "System Health"],
        ]}
        value={tab}
        onChange={setTab}
      >
        {tab === "users" && (
          <section className="card space-y-4">
            <div className="grid gap-2.5 sm:grid-cols-3">
              <input
                type="search"
                placeholder="Search name, email, username…"
                aria-label="Search users"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="obs-input"
              />
              <select aria-label="Filter by role" value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)} className="obs-input text-xs">
                <option value="">All roles</option>
                <option value="athlete">Athlete</option>
                <option value="coach">Coach</option>
                <option value="admin">Admin</option>
              </select>
              <select aria-label="Filter by status" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="obs-input text-xs">
                <option value="">All statuses</option>
                <option value="active">Active</option>
                <option value="suspended">Suspended</option>
              </select>
            </div>

            {users.length === 0 ? (
              <Empty>No user accounts match the current filters.</Empty>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Email</th>
                      <th>Role</th>
                      <th>Status</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.map((u) => (
                      <tr key={u.id}>
                        <td className="text-ink font-medium">{u.full_name}</td>
                        <td className="text-muted">{u.email}</td>
                        <td>
                          {u.id === user.id ? (
                            <Badge tone="lime">{u.role}</Badge>
                          ) : (
                            <select
                              aria-label={`Role for ${u.email}`}
                              disabled={busyId === u.id}
                              value={u.role}
                              onChange={(e) => setRole(u.id, e.target.value as "athlete" | "coach" | "admin")}
                              className="obs-input min-h-[2rem] py-1 text-xs"
                            >
                              <option value="athlete">athlete</option>
                              <option value="coach">coach</option>
                              <option value="admin">admin</option>
                            </select>
                          )}
                        </td>
                        <td>
                          <Badge tone={u.status === "active" ? "cyan" : "danger"}>{u.status}</Badge>
                        </td>
                        <td>
                          {u.id !== user.id &&
                            (u.status === "active" ? (
                              <button type="button" disabled={busyId === u.id} className="btn-secondary min-h-[2rem] px-3 text-xs" onClick={() => setStatus(u.id, "suspended")}>
                                Suspend
                              </button>
                            ) : (
                              <button type="button" disabled={busyId === u.id} className="btn-secondary min-h-[2rem] px-3 text-xs" onClick={() => setStatus(u.id, "active")}>
                                Reactivate
                              </button>
                            ))}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

        {tab === "create" && (
          <form onSubmit={createUser} className="card space-y-4 max-w-2xl">
            <h2 className="flex items-center gap-2 font-display text-lg font-semibold">
              <UserPlus size={17} className="text-lime" aria-hidden="true" />
              Create User Account
            </h2>
            <p className="text-xs text-muted">
              Authorized workflow for provisioning Athlete, Coach, or Admin accounts. Passwords are hashed with Argon2id and never logged.
            </p>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted">
                Full name
                <input required type="text" className="obs-input normal-case text-sm text-ink" value={newUser.full_name} onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })} />
              </label>
              <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted">
                Email
                <input required type="email" className="obs-input normal-case text-sm text-ink" value={newUser.email} onChange={(e) => setNewUser({ ...newUser, email: e.target.value })} />
              </label>
              <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted">
                Username (optional)
                <input type="text" className="obs-input normal-case text-sm text-ink" value={newUser.username} onChange={(e) => setNewUser({ ...newUser, username: e.target.value })} />
              </label>
              <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted">
                Role
                <select className="obs-input normal-case text-sm text-ink" value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value as "athlete" | "coach" | "admin" })}>
                  <option value="athlete">Athlete</option>
                  <option value="coach">Coach</option>
                  <option value="admin">Admin</option>
                </select>
              </label>
              <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted sm:col-span-2">
                Initial Password (min 10 chars, upper, lower, digit, symbol)
                <input required minLength={10} type="password" className="obs-input normal-case text-sm text-ink" value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} />
              </label>
            </div>
            <label className="flex items-center gap-2 text-xs text-muted cursor-pointer w-fit">
              <input type="checkbox" checked={newUser.email_verified} onChange={(e) => setNewUser({ ...newUser, email_verified: e.target.checked })} className="accent-lime" />
              Mark email as verified
            </label>
            <button type="submit" disabled={busyId === "create"} className="btn-primary">
              <UserPlus size={15} aria-hidden="true" />
              {busyId === "create" ? "Creating…" : "Create Account"}
            </button>
          </form>
        )}

        {tab === "assignments" && (
          <div className="space-y-4">
            <form onSubmit={assignCoach} className="card space-y-3">
              <h2 className="flex items-center gap-2 font-display text-lg font-semibold">
                <Link2 size={17} className="text-cyan" aria-hidden="true" />
                Assign Coach to Athlete
              </h2>
              <div className="grid gap-3 sm:grid-cols-3">
                <select required value={assignForm.coach_id} onChange={(e) => setAssignForm({ ...assignForm, coach_id: e.target.value })} className="obs-input text-xs">
                  <option value="">Select coach…</option>
                  {coachChoices.map((c) => (
                    <option key={c.id} value={c.id}>{c.full_name} ({c.role})</option>
                  ))}
                </select>
                <select required value={assignForm.athlete_id} onChange={(e) => setAssignForm({ ...assignForm, athlete_id: e.target.value })} className="obs-input text-xs">
                  <option value="">Select athlete…</option>
                  {athleteChoices.map((a) => (
                    <option key={a.id} value={a.id}>{a.full_name} ({a.email})</option>
                  ))}
                </select>
                <input type="text" placeholder="Reason (optional)" value={assignForm.reason} onChange={(e) => setAssignForm({ ...assignForm, reason: e.target.value })} className="obs-input text-xs" />
              </div>
              <label className="flex items-center gap-2 text-xs text-muted cursor-pointer w-fit">
                <input type="checkbox" checked={assignForm.grant_consent} onChange={(e) => setAssignForm({ ...assignForm, grant_consent: e.target.checked })} className="accent-lime" />
                Also enable coach data-sharing consent on athlete profile
              </label>
              <button type="submit" disabled={busyId === "assign" || !assignForm.coach_id || !assignForm.athlete_id} className="btn-primary text-xs">
                Assign Coach
              </button>
            </form>

            <section className="card space-y-3">
              <h3 className="font-display text-base font-semibold">Relationships ({rels.length})</h3>
              {rels.length === 0 ? (
                <Empty>No coach-athlete assignments recorded yet.</Empty>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-xs">
                    <thead>
                      <tr>
                        <th>Coach</th>
                        <th>Athlete</th>
                        <th>Status</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rels.map((r) => (
                        <tr key={r.relationship_id}>
                          <td className="text-ink">{r.coach_name || r.coach_email || r.coach_id}</td>
                          <td className="text-muted">{r.athlete_name || r.athlete_email || r.athlete_id}</td>
                          <td>
                            <Badge tone={r.status === "active" ? "lime" : r.status === "invited" ? "cyan" : "neutral"}>
                              {r.status}
                            </Badge>
                          </td>
                          <td>
                            {r.status !== "revoked" && (
                              <button type="button" disabled={busyId === r.relationship_id} onClick={() => revokeRel(r.relationship_id)} className="btn-secondary min-h-[1.8rem] px-2.5 text-[11px] text-danger">
                                <Trash2 size={12} aria-hidden="true" />
                                Revoke
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        )}

        {tab === "audit" && (
          <section className="card space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-lg font-semibold">Security Audit Events ({events.length})</h2>
              <select aria-label="Filter by event type" value={eventFilter} onChange={(e) => setEventFilter(e.target.value)} className="obs-input w-56 text-xs">
                <option value="">All event types</option>
                <option value="admin.user_created">admin.user_created</option>
                <option value="admin.user_role_changed">admin.user_role_changed</option>
                <option value="admin.user_status_changed">admin.user_status_changed</option>
                <option value="admin.coach_assigned">admin.coach_assigned</option>
                <option value="admin.coach_unassigned">admin.coach_unassigned</option>
              </select>
            </div>
            {events.length === 0 ? (
              <Empty>No audit events recorded yet.</Empty>
            ) : (
              <ul className="divide-y divide-line/70 text-xs">
                {events.map((ev, i) => (
                  <li key={i} className="flex flex-wrap justify-between gap-2 py-2.5">
                    <span>
                      <strong className="font-mono text-ink">{ev.event_type}</strong>
                      <span className="text-muted"> · target {ev.user_id ?? "—"} · actor {ev.actor_id ?? "—"}</span>
                    </span>
                    <span className="font-mono text-muted">
                      {ev.created_at ? new Date(ev.created_at).toLocaleString() : ""}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {tab === "system" && (
          <section className="card space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-lg font-semibold">Platform Health &amp; Services</h2>
              <Badge tone={health?.overall === "healthy" || health?.status === "ok" ? "lime" : "warn"}>
                {health?.overall ?? health?.status ?? "unknown"}
              </Badge>
            </div>
            <pre className="overflow-auto rounded-xl border border-line bg-obsidian p-4 font-mono text-xs text-slate-200">
              {JSON.stringify(health ?? { message: "Health endpoint unavailable" }, null, 2)}
            </pre>
            <div className="flex flex-wrap gap-2.5">
              <Link to="/knowledge" className="btn-secondary text-xs">Manage Knowledge Base</Link>
              <Link to="/research" className="btn-secondary text-xs">Open Research Lab</Link>
              <Link to="/usage" className="btn-secondary text-xs">AI Usage Analytics</Link>
            </div>
          </section>
        )}
      </Tabs>
    </div>
  );
}
