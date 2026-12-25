import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowDown, ArrowUp, Copy, Play, Plus, Trash2 } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { Empty, ErrorNote, Loading, PageHeader } from "../components/ui";
import type { Exercise, ExercisePrescription, WorkoutTemplate } from "../types/training";

export function WorkoutBuilder() {
  const { authFetch, user } = useAuth();
  const navigate = useNavigate();
  const [catalog, setCatalog] = useState<Exercise[]>([]);
  const [templates, setTemplates] = useState<WorkoutTemplate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [objective, setObjective] = useState("strength");
  const [items, setItems] = useState<ExercisePrescription[]>([]);
  const [pickId, setPickId] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    try {
      const [exR, wkR] = await Promise.all([
        authFetch("/api/v1/exercises?page_size=100"),
        authFetch("/api/v1/workouts?page_size=50"),
      ]);
      if (exR.ok) {
        const d = await exR.json();
        setCatalog(d.items || []);
        if (!pickId && d.items?.[0]) setPickId(d.items[0].exercise_id);
      }
      if (wkR.ok) {
        const d = await wkR.json();
        setTemplates(d.items || []);
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (user) loadAll();
    else setLoading(false);
  }, [user]);

  const addExercise = () => {
    const ex = catalog.find((c) => c.exercise_id === pickId);
    if (!ex) return;
    setItems((prev) => [
      ...prev,
      ex.exercise_type === "cardio" || ex.exercise_type === "timed"
        ? { exercise_id: ex.exercise_id, exercise_name: ex.name, order: prev.length, sets: 3, duration_seconds: 45, rest_seconds: 60 }
        : { exercise_id: ex.exercise_id, exercise_name: ex.name, order: prev.length, sets: 3, reps: 8, weight_kg: 0, rest_seconds: 90 },
    ]);
  };

  const move = (idx: number, dir: -1 | 1) => {
    const next = [...items];
    const target = idx + dir;
    if (target < 0 || target >= next.length) return;
    [next[idx], next[target]] = [next[target], next[idx]];
    setItems(next.map((it, i) => ({ ...it, order: i })));
  };

  const updateItem = (idx: number, patch: Partial<ExercisePrescription>) => {
    setItems((prev) => prev.map((it, i) => (i === idx ? { ...it, ...patch } : it)));
  };

  const saveWorkout = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setMessage("");
    if (items.length === 0) {
      setError("Add at least one exercise to the workout.");
      return;
    }
    const url = editingId ? `/api/v1/workouts/${editingId}` : "/api/v1/workouts";
    const method = editingId ? "PATCH" : "POST";
    const r = await authFetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, description, objective, exercises: items }),
    });
    if (!r.ok) {
      const b = await r.json().catch(() => null);
      setError(typeof b?.detail === "string" ? b.detail : `HTTP ${r.status}`);
      return;
    }
    setMessage(editingId ? "Workout template updated." : "Workout template saved.");
    setName("");
    setDescription("");
    setItems([]);
    setEditingId(null);
    loadAll();
  };

  const startFromTemplate = async (wk: WorkoutTemplate) => {
    const r = await authFetch("/api/v1/training/sessions/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ workout_id: wk.workout_id }),
    });
    if (r.ok) {
      const ses = await r.json();
      navigate(`/training/session/${ses.session_id}`);
    } else {
      setError(`Could not start workout (HTTP ${r.status})`);
    }
  };

  const duplicate = async (id: string) => {
    const r = await authFetch(`/api/v1/workouts/${id}/duplicate`, { method: "POST" });
    if (r.ok) loadAll();
  };

  const remove = async (id: string) => {
    const r = await authFetch(`/api/v1/workouts/${id}`, { method: "DELETE" });
    if (r.ok) loadAll();
  };

  if (!user) return <Empty>Please <Link to="/login" className="link">sign in</Link> to build workouts.</Empty>;
  if (loading) return <Loading>Loading Workout Builder…</Loading>;

  return (
    <div className="space-y-6">
      <PageHeader title="Workout Builder">Build reusable workout templates with custom sets, reps, loads, duration, and rest periods.</PageHeader>
      {error && <ErrorNote>{error}</ErrorNote>}
      {message && <p className="rounded-md border border-good/50 bg-good/10 px-4 py-2 text-good">{message}</p>}

      <form onSubmit={saveWorkout} className="card space-y-4">
        <div className="grid gap-3 md:grid-cols-3">
          <input required placeholder="Workout name" value={name} onChange={(e) => setName(e.target.value)} className="rounded-md border border-edge bg-night px-3 md:col-span-2" />
          <select value={objective} onChange={(e) => setObjective(e.target.value)}>
            <option value="strength">Strength</option>
            <option value="hypertrophy">Hypertrophy</option>
            <option value="conditioning">Conditioning</option>
            <option value="mobility">Mobility</option>
            <option value="general_fitness">General Fitness</option>
          </select>
        </div>
        <textarea placeholder="Description / coaching cues" value={description} onChange={(e) => setDescription(e.target.value)} className="w-full rounded-md border border-edge bg-night px-3 py-2" />

        <div className="flex flex-wrap gap-2">
          <select aria-label="Select exercise" value={pickId} onChange={(e) => setPickId(e.target.value)} className="flex-1 min-w-[200px]">
            {catalog.map((c) => <option key={c.exercise_id} value={c.exercise_id}>{c.name} ({c.category})</option>)}
          </select>
          <button type="button" onClick={addExercise} className="btn-secondary"><Plus size={16} /> Add Exercise</button>
        </div>

        {items.length > 0 && (
          <div className="space-y-2">
            {items.map((it, idx) => (
              <div key={`${it.exercise_id}-${idx}`} className="rounded-lg border border-line bg-night p-3 space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold">{idx + 1}. {it.exercise_name ?? it.exercise_id}</span>
                  <div className="flex gap-1">
                    <button type="button" aria-label="Move up" onClick={() => move(idx, -1)} className="btn-secondary px-2"><ArrowUp size={14} /></button>
                    <button type="button" aria-label="Move down" onClick={() => move(idx, 1)} className="btn-secondary px-2"><ArrowDown size={14} /></button>
                    <button type="button" aria-label="Remove" onClick={() => setItems(items.filter((_, i) => i !== idx))} className="btn-secondary px-2 text-red-300"><Trash2 size={14} /></button>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-2 sm:grid-cols-5 text-sm">
                  <label className="flex flex-col text-muted">Sets
                    <input type="number" min={1} max={20} value={it.sets ?? ""} onChange={(e) => updateItem(idx, { sets: e.target.value ? Number(e.target.value) : null })} className="rounded border border-edge bg-panel px-2 text-slate-100" />
                  </label>
                  <label className="flex flex-col text-muted">Reps
                    <input type="number" min={1} max={200} value={it.reps ?? ""} onChange={(e) => updateItem(idx, { reps: e.target.value ? Number(e.target.value) : null })} className="rounded border border-edge bg-panel px-2 text-slate-100" />
                  </label>
                  <label className="flex flex-col text-muted">Weight (kg)
                    <input type="number" min={0} step="0.5" value={it.weight_kg ?? ""} onChange={(e) => updateItem(idx, { weight_kg: e.target.value !== "" ? Number(e.target.value) : null })} className="rounded border border-edge bg-panel px-2 text-slate-100" />
                  </label>
                  <label className="flex flex-col text-muted">Duration (s)
                    <input type="number" min={5} value={it.duration_seconds ?? ""} onChange={(e) => updateItem(idx, { duration_seconds: e.target.value ? Number(e.target.value) : null })} className="rounded border border-edge bg-panel px-2 text-slate-100" />
                  </label>
                  <label className="flex flex-col text-muted">Rest (s)
                    <input type="number" min={0} value={it.rest_seconds} onChange={(e) => updateItem(idx, { rest_seconds: Number(e.target.value) || 0 })} className="rounded border border-edge bg-panel px-2 text-slate-100" />
                  </label>
                </div>
              </div>
            ))}
          </div>
        )}

        <div className="flex gap-2">
          <button type="submit" className="btn-primary">{editingId ? "Update Template" : "Save Workout Template"}</button>
          {editingId && <button type="button" className="btn-secondary" onClick={() => { setEditingId(null); setName(""); setDescription(""); setItems([]); }}>Cancel</button>}
        </div>
      </form>

      <section className="space-y-3">
        <h2 className="text-xl">Saved Templates</h2>
        {templates.length === 0 ? <Empty>No workout templates yet. Create your first one above.</Empty> : (
          <div className="grid gap-4 md:grid-cols-2">
            {templates.map((wk) => (
              <div key={wk.workout_id} className="card space-y-3">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-bold text-lg">{wk.name}</p>
                    <p className="text-xs text-muted">{wk.objective} · {wk.exercises.length} exercises · ~{wk.estimated_duration_minutes} min</p>
                  </div>
                  <button type="button" onClick={() => startFromTemplate(wk)} className="btn-primary"><Play size={14} /> Start</button>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button type="button" className="btn-secondary text-sm" onClick={() => { setEditingId(wk.workout_id); setName(wk.name); setDescription(wk.description); setObjective(wk.objective); setItems(wk.exercises); }}>Edit</button>
                  <button type="button" className="btn-secondary text-sm" onClick={() => duplicate(wk.workout_id)}><Copy size={14} /> Duplicate</button>
                  <button type="button" className="btn-secondary text-sm text-red-300" onClick={() => remove(wk.workout_id)}><Trash2 size={14} /> Delete</button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
