import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Pause, Play, Sparkles } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { Empty, ErrorNote, Loading, PageHeader } from "../components/ui";
import type { TrainingPlan } from "../types/training";

export function TrainingPlans() {
  const { authFetch, user } = useAuth();
  const navigate = useNavigate();
  const [plans, setPlans] = useState<TrainingPlan[]>([]);
  const [selected, setSelected] = useState<TrainingPlan | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = () => {
    setLoading(true);
    authFetch("/api/v1/training/plans?page_size=50")
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((d) => setPlans(d.items || []))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (user) load();
    else setLoading(false);
  }, [user]);

  const inspect = async (planId: string) => {
    const r = await authFetch(`/api/v1/training/plans/${planId}`);
    if (r.ok) setSelected(await r.json());
  };

  const transition = async (planId: string, action: "activate" | "pause" | "complete") => {
    const r = await authFetch(`/api/v1/training/plans/${planId}/${action}`, { method: "POST" });
    if (r.ok) {
      load();
      if (selected?.plan_id === planId) inspect(planId);
    } else {
      setError(`Could not ${action} plan (HTTP ${r.status})`);
    }
  };

  const startDay = async (planId: string, dayOfWeek: number) => {
    const r = await authFetch("/api/v1/training/sessions/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ plan_id: planId, day_of_week: dayOfWeek }),
    });
    if (r.ok) {
      const ses = await r.json();
      navigate(`/training/session/${ses.session_id}`);
    }
  };

  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader title="Training Plans">
          Periodized multi-week training plans with explicit phases, weekly schedules, and version history.
        </PageHeader>
        <Empty>Please <Link to="/login" className="link">sign in</Link> to manage training plans.</Empty>
      </div>
    );
  }
  if (loading) return <Loading>Loading training plans…</Loading>;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Training Plans"
        actions={<Link to="/training/plans/create" className="btn-primary"><Sparkles size={16} /> Generate New Plan</Link>}
      >
        Periodized multi-week training plans with explicit phases, weekly schedules, and version history.
      </PageHeader>
      {error && <ErrorNote onRetry={load}>{error}</ErrorNote>}

      {plans.length === 0 ? (
        <Empty>No training plans yet. <Link to="/training/plans/create" className="link">Create your first intelligent plan</Link>.</Empty>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {plans.map((p) => (
            <div key={p.plan_id} className="card space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-xl">{p.title}</h2>
                  <p className="text-sm text-muted">
                    {p.duration_weeks} weeks · {p.days_per_week} days/wk · {p.periodization_strategy} · v{p.version}
                  </p>
                </div>
                <span className={`rounded px-2 py-0.5 text-xs font-bold ${p.status === "active" ? "bg-good/20 text-good" : "bg-raised text-muted"}`}>
                  {p.status}
                </span>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" className="btn-secondary text-sm" onClick={() => inspect(p.plan_id)}>View Details</button>
                {p.status !== "active" && <button type="button" className="btn-primary text-sm" onClick={() => transition(p.plan_id, "activate")}><Play size={14} /> Activate</button>}
                {p.status === "active" && <button type="button" className="btn-secondary text-sm" onClick={() => transition(p.plan_id, "pause")}><Pause size={14} /> Pause</button>}
              </div>
            </div>
          ))}
        </div>
      )}

      {selected && (
        <section className="card space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-2xl">{selected.title} (v{selected.version})</h2>
              <p className="text-sm text-muted">{selected.progression_strategy}</p>
            </div>
            <button type="button" className="btn-secondary" onClick={() => setSelected(null)}>Close</button>
          </div>

          <div className="grid gap-2 md:grid-cols-4">
            {selected.phases.map((ph) => (
              <div key={ph.phase_number} className="rounded-lg border border-line bg-night p-3 text-sm">
                <p className="font-bold text-cyan">{ph.name}</p>
                <p className="text-xs text-muted">Weeks {ph.start_week}–{ph.end_week} · RPE {ph.target_rpe_range}</p>
                <p className="mt-1 text-slate-300">{ph.intensity_guidance}</p>
              </div>
            ))}
          </div>

          <div className="space-y-2">
            <h3 className="font-bold">Weekly Schedule</h3>
            <div className="grid gap-2 md:grid-cols-2 lg:grid-cols-3">
              {selected.weekly_schedule.map((d) => (
                <div key={d.day_of_week} className="rounded-lg border border-line bg-night p-3 space-y-2 text-sm">
                  <div className="flex items-center justify-between">
                    <span className="font-bold">{d.day_label}</span>
                    {!d.is_recovery_day && (
                      <button type="button" onClick={() => startDay(selected.plan_id, d.day_of_week)} className="text-cyan text-xs font-bold hover:underline">
                        Start →
                      </button>
                    )}
                  </div>
                  <p className="text-slate-200">{d.title}</p>
                  {d.is_recovery_day ? (
                    <p className="text-xs text-muted">Recovery / Rest</p>
                  ) : (
                    <ul className="space-y-0.5 text-xs text-muted">
                      {d.exercises.map((ex, i) => (
                        <li key={i}>{ex.exercise_name ?? ex.exercise_id} — {ex.sets ? `${ex.sets}×${ex.reps ?? "—"}` : `${ex.duration_seconds ?? 0}s`}{ex.weight_kg ? ` @ ${ex.weight_kg}kg` : ""}</li>
                      ))}
                    </ul>
                  )}
                </div>
              ))}
            </div>
          </div>

          {selected.versions && selected.versions.length > 0 && (
            <div className="space-y-1 text-sm">
              <h3 className="font-bold">Version History</h3>
              <ul className="divide-y divide-line text-muted">
                {selected.versions.map((v) => (
                  <li key={v.version_number} className="py-1 flex justify-between">
                    <span>v{v.version_number}: {v.change_summary}</span>
                    <span className="text-xs">{v.created_at.slice(0, 10)}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
