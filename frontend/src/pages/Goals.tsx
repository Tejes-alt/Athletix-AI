import { useEffect, useState } from "react";
import { Check, Plus, Target } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { AuthGate, Badge, Empty, ErrorNote, Loading, PageHeader, ProgressBar } from "../components/ui";

type Goal = {
  goal_id: string;
  title: string;
  category: string;
  baseline_value: number;
  target_value: number;
  current_value: number;
  unit: string;
  target_date: string;
  progress_percentage: number;
  status: string;
};

export function Goals() {
  const { authFetch, user } = useAuth();
  const [goals, setGoals] = useState<Goal[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    title: "",
    category: "strength",
    baseline_value: 0,
    target_value: 100,
    unit: "kg",
    target_date: "2027-06-01",
  });

  const load = () => {
    setLoading(true);
    setError("");
    authFetch("/api/v1/evolution/goals")
      .then(async (r) => {
        if (!r.ok) throw new Error(`Failed to load goals (HTTP ${r.status})`);
        return r.json();
      })
      .then((d) => setGoals(d.items || []))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (user) load();
    else setLoading(false);
  }, [user]);

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    const r = await authFetch("/api/v1/evolution/goals", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(form),
    });
    if (r.ok) {
      setForm({ ...form, title: "" });
      load();
    } else setError(`Could not create goal (HTTP ${r.status})`);
  };

  const updateVal = async (goalId: string, val: number) => {
    const r = await authFetch(`/api/v1/evolution/goals/${goalId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ current_value: val }),
    });
    if (r.ok) load();
    else setError(`Could not update goal (HTTP ${r.status})`);
  };

  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Target Tracking" title="Performance Goals">
          Set measurable athletic targets, update progress, and track milestones against your real backend history.
        </PageHeader>
        <AuthGate title="Sign in to manage goals" description="Create and track measurable strength, endurance, mobility, and consistency goals." />
      </div>
    );
  }
  if (loading) return <Loading>Loading goals…</Loading>;

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Target Tracking" title="Performance Goals">
        Set measurable targets, log progress updates, and track completed milestones.
      </PageHeader>
      {error && <ErrorNote onRetry={load}>{error}</ErrorNote>}

      <form onSubmit={create} className="card grid gap-3 md:grid-cols-6 items-end text-xs">
        <label className="flex flex-col gap-1 font-mono uppercase tracking-wider text-muted md:col-span-2">
          Title
          <input required type="text" placeholder="e.g. Back Squat 100kg" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="obs-input" />
        </label>
        <label className="flex flex-col gap-1 font-mono uppercase tracking-wider text-muted">
          Category
          <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} className="obs-input">
            <option value="strength">Strength</option>
            <option value="endurance">Endurance</option>
            <option value="mobility">Mobility</option>
            <option value="consistency">Consistency</option>
            <option value="personal">Personal</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 font-mono uppercase tracking-wider text-muted">
          Target
          <input type="number" min={1} value={form.target_value} onChange={(e) => setForm({ ...form, target_value: Number(e.target.value) })} className="obs-input" />
        </label>
        <label className="flex flex-col gap-1 font-mono uppercase tracking-wider text-muted">
          Unit
          <input type="text" value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })} className="obs-input" />
        </label>
        <button type="submit" className="btn-primary w-full">
          <Plus size={15} aria-hidden="true" />
          Add Goal
        </button>
      </form>

      {goals.length === 0 ? (
        <Empty icon={Target} title="No goals created yet">
          Add your first measurable target above to start tracking milestones.
        </Empty>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {goals.map((g) => (
            <article key={g.goal_id} className="card space-y-3 text-sm">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="font-display text-lg font-semibold text-ink">{g.title}</p>
                  <p className="font-mono text-[11px] uppercase tracking-wider text-muted">
                    {g.category} · Due {g.target_date}
                  </p>
                </div>
                <Badge tone={g.status === "completed" ? "lime" : "cyan"}>{g.status}</Badge>
              </div>
              <ProgressBar value={g.progress_percentage} tone={g.status === "completed" ? "lime" : "cyan"} label={g.title} />
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs text-slate-200 tabular-nums">
                  {g.current_value} / {g.target_value} {g.unit} ({Math.round(g.progress_percentage)}%)
                </span>
                {g.status !== "completed" && (
                  <button
                    type="button"
                    onClick={() => updateVal(g.goal_id, g.target_value)}
                    className="btn-secondary min-h-[2rem] px-3 py-1 text-xs text-lime border-lime/25 hover:bg-lime-soft"
                  >
                    <Check size={13} aria-hidden="true" />
                    Mark Achieved
                  </button>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
