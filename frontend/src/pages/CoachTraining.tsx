import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { MessageSquarePlus, ShieldCheck, ShieldOff } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { Empty, ErrorNote, Loading, PageHeader } from "../components/ui";

type CoachAthlete = {
  athlete_id: string;
  full_name: string;
  primary_sport?: string | null;
  experience_level?: string | null;
  consent_granted: boolean;
  training_summary?: {
    completed_sessions_30d: number;
    pending_recommendations: number;
    active_plan_title?: string | null;
  };
};

export function CoachTraining() {
  const { authFetch, user } = useAuth();
  const [athletes, setAthletes] = useState<CoachAthlete[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [noteTarget, setNoteTarget] = useState<string | null>(null);
  const [noteText, setNoteText] = useState("");
  const [msg, setMsg] = useState("");

  const load = () => {
    setLoading(true);
    authFetch("/api/v1/coach/training/athletes")
      .then(async (r) => {
        if (!r.ok) throw new Error(r.status === 403 ? "Coach or administrator role required." : `HTTP ${r.status}`);
        return r.json();
      })
      .then((d) => setAthletes(d.items || []))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (user) load();
    else setLoading(false);
  }, [user]);

  const sendNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!noteTarget) return;
    const r = await authFetch(`/api/v1/coach/training/athletes/${noteTarget}/notes`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ note: noteText, category: "progression" }),
    });
    if (r.ok) {
      setMsg("Coaching note saved.");
      setNoteText("");
      setNoteTarget(null);
    } else {
      setError(`Could not add note (HTTP ${r.status})`);
    }
  };

  if (!user) return <Empty>Please <Link to="/login" className="link">sign in</Link> as a coach.</Empty>;
  if (loading) return <Loading>Loading assigned athletes…</Loading>;

  return (
    <div className="space-y-6">
      <PageHeader title="Coach Training Management">
        Authorized view of assigned athletes, consent status, active plans, and coaching feedback notes.
      </PageHeader>
      {error && <ErrorNote onRetry={load}>{error}</ErrorNote>}
      {msg && <p className="rounded-md border border-good/50 bg-good/10 px-4 py-2 text-good">{msg}</p>}

      {athletes.length === 0 ? (
        <Empty>No active assigned athletes found. Manage invitations from your <Link to="/coach-dashboard" className="link">Coach Dashboard</Link>.</Empty>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {athletes.map((a) => (
            <div key={a.athlete_id} className="card space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-xl">{a.full_name}</h2>
                  <p className="text-xs text-muted">{a.primary_sport || "General"} · {a.experience_level || "Unspecified"}</p>
                </div>
                {a.consent_granted ? (
                  <span className="flex items-center gap-1 rounded bg-good/20 px-2 py-0.5 text-xs text-good"><ShieldCheck size={12} /> Consented</span>
                ) : (
                  <span className="flex items-center gap-1 rounded bg-amber-500/20 px-2 py-0.5 text-xs text-amber-300"><ShieldOff size={12} /> No consent</span>
                )}
              </div>
              {a.training_summary && (
                <div className="grid grid-cols-3 gap-2 text-center text-xs">
                  <div className="rounded bg-night p-2"><p className="text-muted">Sessions</p><p className="font-bold text-cyan text-base">{a.training_summary.completed_sessions_30d}</p></div>
                  <div className="rounded bg-night p-2"><p className="text-muted">Pending Recs</p><p className="font-bold text-violet text-base">{a.training_summary.pending_recommendations}</p></div>
                  <div className="rounded bg-night p-2"><p className="text-muted">Plan</p><p className="truncate font-bold">{a.training_summary.active_plan_title || "None"}</p></div>
                </div>
              )}
              {a.consent_granted && (
                <button type="button" onClick={() => setNoteTarget(a.athlete_id)} className="btn-secondary text-sm">
                  <MessageSquarePlus size={14} /> Add Coaching Note
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      {noteTarget && (
        <form onSubmit={sendNote} className="card space-y-3">
          <h3 className="font-bold">Add Coaching Note</h3>
          <textarea required placeholder="Feedback on execution, load progression, or recovery…" value={noteText} onChange={(e) => setNoteText(e.target.value)} className="w-full rounded-md border border-edge bg-night px-3 py-2" />
          <div className="flex gap-2">
            <button type="submit" className="btn-primary">Save Note</button>
            <button type="button" className="btn-secondary" onClick={() => setNoteTarget(null)}>Cancel</button>
          </div>
        </form>
      )}
    </div>
  );
}
