import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Dumbbell, MailPlus, Users } from "lucide-react";
import { AuthGate, Badge, Empty, ErrorNote, Loading, PageHeader } from "../components/ui";
import { useAuth } from "../context/AuthContext";

type AssignedAthlete = {
  athlete_id: string;
  full_name: string;
  primary_sport?: string;
  completion_percentage?: number;
};

type Invitation = {
  relationship_id: string;
  athlete_email: string;
  status: string;
};

export function CoachDashboard() {
  const { user, loading: authLoading, authFetch } = useAuth();
  const [athletes, setAthletes] = useState<AssignedAthlete[]>([]);
  const [invites, setInvites] = useState<Invitation[]>([]);
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [note, setNote] = useState("");

  const load = useCallback(async () => {
    if (!user || (user.role !== "coach" && user.role !== "admin")) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [aRes, iRes] = await Promise.all([
        authFetch("/api/v1/coaches/me/athletes"),
        authFetch("/api/v1/coaches/me/invitations"),
      ]);
      if (!aRes.ok) throw new Error(`Failed to load assigned athletes (HTTP ${aRes.status})`);
      if (!iRes.ok) throw new Error(`Failed to load invitations (HTTP ${iRes.status})`);
      const [a, i] = await Promise.all([aRes.json(), iRes.json()]);
      setAthletes(Array.isArray(a) ? a : []);
      setInvites(Array.isArray(i) ? i : []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load Coach Dashboard");
    } finally {
      setLoading(false);
    }
  }, [user, authFetch]);

  useEffect(() => {
    if (!authLoading) load();
  }, [authLoading, load]);

  if (authLoading || loading) return <Loading>Loading Coach Dashboard…</Loading>;
  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Roster Management" title="Coach Dashboard">
          Manage assigned athletes, training programs, assessments, and invitations.
        </PageHeader>
        <AuthGate title="Coach sign-in required" description="Sign in with a Coach or Administrator account to view assigned athletes." />
      </div>
    );
  }
  if (user.role !== "coach" && user.role !== "admin") {
    return <ErrorNote>Coach or administrator access required.</ErrorNote>;
  }

  async function invite(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    setNote("");
    try {
      const r = await authFetch("/api/v1/coaches/me/invitations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ athlete_email: email, message }),
      });
      const b = await r.json().catch(() => null);
      if (!r.ok) setError(typeof b?.detail === "string" ? b.detail : `HTTP ${r.status}`);
      else {
        setEmail("");
        setMessage("");
        setNote("Invitation sent.");
        await load();
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Roster Management"
        title="Coach Dashboard"
        actions={
          <Link to="/coach/training" className="btn-secondary text-xs">
            <Dumbbell size={14} aria-hidden="true" />
            Coach Training Workspace
          </Link>
        }
      >
        Only explicitly assigned and consented athletes are visible here.
      </PageHeader>

      {error && <ErrorNote onRetry={load}>{error}</ErrorNote>}
      {note && <p role="status" className="rounded-card border border-lime/30 bg-lime-soft px-4 py-2.5 text-sm text-lime">{note}</p>}

      <form className="card flex flex-wrap items-center gap-2.5" onSubmit={invite}>
        <input
          type="email"
          required
          placeholder="Athlete email"
          aria-label="Athlete email"
          className="obs-input flex-1 min-w-[200px]"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <input
          type="text"
          placeholder="Optional invitation message"
          aria-label="Invitation message"
          className="obs-input flex-1 min-w-[200px]"
          value={message}
          onChange={(e) => setMessage(e.target.value)}
        />
        <button className="btn-primary" type="submit" disabled={busy}>
          <MailPlus size={15} aria-hidden="true" />
          {busy ? "Sending…" : "Invite Athlete"}
        </button>
      </form>

      <section className="card space-y-3">
        <h2 className="flex items-center gap-2 font-display text-xl font-semibold">
          <Users size={17} className="text-lime" aria-hidden="true" />
          Assigned Athletes ({athletes.length})
        </h2>
        {!athletes.length ? (
          <Empty>No assigned athletes yet. Invite an athlete above or ask an administrator to assign one.</Empty>
        ) : (
          <ul className="divide-y divide-line/70 text-sm">
            {athletes.map((a) => (
              <li key={a.athlete_id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                <span>
                  <strong className="text-ink">{a.full_name}</strong>
                  <span className="text-muted"> · {a.primary_sport || "No sport set"}</span>
                </span>
                <Badge tone="cyan">Profile {a.completion_percentage ?? 0}%</Badge>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="card space-y-3">
        <h2 className="font-display text-xl font-semibold">Invitations ({invites.length})</h2>
        {!invites.length ? (
          <Empty>No invitations sent yet.</Empty>
        ) : (
          <ul className="divide-y divide-line/70 text-sm">
            {invites.map((i) => (
              <li key={i.relationship_id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                <span className="text-ink">{i.athlete_email}</span>
                <Badge tone={i.status === "active" ? "lime" : i.status === "invited" ? "cyan" : "neutral"}>
                  {i.status}
                </Badge>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
