import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Plus, Search, ShieldAlert, X } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { Empty, ErrorNote, Loading, PageHeader } from "../components/ui";
import type { Exercise } from "../types/training";

const CATEGORIES = ["", "strength", "hypertrophy", "mobility", "flexibility", "conditioning", "plyometrics", "balance", "stability", "rehab_low_intensity"];
const DIFFICULTIES = ["", "beginner", "intermediate", "advanced"];

export function ExerciseLibrary() {
  const { authFetch, user } = useAuth();
  const [items, setItems] = useState<Exercise[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [q, setQ] = useState("");
  const [category, setCategory] = useState("");
  const [difficulty, setDifficulty] = useState("");
  const [equipment, setEquipment] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Exercise | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ name: "", description: "", category: "strength", difficulty: "beginner", muscle: "core", equipment: "bodyweight", instruction: "" });

  const load = () => {
    setLoading(true);
    setError("");
    const params = new URLSearchParams({ page: String(page), page_size: "12" });
    if (q) params.set("q", q);
    if (category) params.set("category", category);
    if (difficulty) params.set("difficulty", difficulty);
    if (equipment) params.set("equipment", equipment);
    authFetch(`/api/v1/exercises?${params.toString()}`)
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((d) => {
        setItems(d.items || []);
        setTotal(d.total || 0);
        setPages(d.pages || 1);
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (user) load();
    else setLoading(false);
  }, [user, page, category, difficulty]);

  const openDetail = async (id: string) => {
    const r = await authFetch(`/api/v1/exercises/${id}`);
    if (r.ok) setSelected(await r.json());
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const r = await authFetch("/api/v1/exercises", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: form.name,
        description: form.description,
        category: form.category,
        difficulty: form.difficulty,
        primary_muscle_groups: form.muscle.split(",").map((s) => s.trim()).filter(Boolean),
        equipment: form.equipment.split(",").map((s) => s.trim()).filter(Boolean),
        instructions: [form.instruction || "Perform with controlled technique."],
      }),
    });
    if (!r.ok) {
      setError(`Could not create exercise (HTTP ${r.status})`);
      return;
    }
    setShowCreate(false);
    setForm({ name: "", description: "", category: "strength", difficulty: "beginner", muscle: "core", equipment: "bodyweight", instruction: "" });
    load();
  };

  if (!user) return <Empty>Please <Link to="/login" className="link">sign in</Link> to browse the Exercise Library.</Empty>;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Exercise Library"
        actions={
          (user.role === "admin" || user.role === "coach") ? (
            <button type="button" onClick={() => setShowCreate(true)} className="btn-primary">
              <Plus size={16} aria-hidden /> {user.role === "admin" ? "Add Global Exercise" : "Add Private Exercise"}
            </button>
          ) : undefined
        }
      >
        {total} exercises across strength, hypertrophy, conditioning, plyometrics, mobility, balance, and low-intensity movements.
      </PageHeader>

      <div className="card grid gap-3 md:grid-cols-4">
        <div className="relative md:col-span-2">
          <Search size={16} className="absolute left-3 top-3.5 text-muted" aria-hidden />
          <input
            aria-label="Search exercises"
            placeholder="Search by name or muscle…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && (setPage(1), load())}
            className="w-full rounded-md border border-edge bg-night pl-9 pr-3 text-slate-100"
          />
        </div>
        <select aria-label="Category filter" value={category} onChange={(e) => { setCategory(e.target.value); setPage(1); }}>
          {CATEGORIES.map((c) => <option key={c || "all"} value={c}>{c ? c.replace(/_/g, " ") : "All categories"}</option>)}
        </select>
        <div className="flex gap-2">
          <select aria-label="Difficulty filter" value={difficulty} onChange={(e) => { setDifficulty(e.target.value); setPage(1); }} className="flex-1">
            {DIFFICULTIES.map((d) => <option key={d || "all"} value={d}>{d || "All levels"}</option>)}
          </select>
          <button type="button" className="btn-secondary" onClick={() => { setPage(1); load(); }}>Filter</button>
        </div>
        <input
          aria-label="Equipment filter"
          placeholder="Equipment (e.g. barbell, dumbbell, mat)…"
          value={equipment}
          onChange={(e) => setEquipment(e.target.value)}
          className="rounded-md border border-edge bg-night px-3 text-slate-100 md:col-span-2"
        />
      </div>

      {error && <ErrorNote onRetry={load}>{error}</ErrorNote>}
      {loading ? <Loading>Loading exercises…</Loading> : items.length === 0 ? (
        <Empty>No exercises matched your filters.</Empty>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {items.map((ex) => (
            <button
              type="button"
              key={ex.exercise_id}
              onClick={() => openDetail(ex.exercise_id)}
              className="card text-left hover:border-cyan transition-colors space-y-2"
            >
              <div className="flex items-start justify-between gap-2">
                <p className="font-bold text-base">{ex.name}</p>
                <span className="rounded bg-raised px-2 py-0.5 text-xs text-cyan">{ex.difficulty}</span>
              </div>
              <p className="line-clamp-2 text-sm text-muted">{ex.description}</p>
              <div className="flex flex-wrap gap-1 text-xs">
                <span className="rounded border border-line px-2 py-0.5">{ex.category.replace(/_/g, " ")}</span>
                {ex.primary_muscle_groups.slice(0, 2).map((m) => (
                  <span key={m} className="rounded border border-line px-2 py-0.5 text-slate-300">{m.replace(/_/g, " ")}</span>
                ))}
              </div>
            </button>
          ))}
        </div>
      )}

      {pages > 1 && (
        <div className="flex items-center justify-between">
          <button type="button" className="btn-secondary" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</button>
          <span className="text-sm text-muted">Page {page} of {pages}</span>
          <button type="button" className="btn-secondary" disabled={page >= pages} onClick={() => setPage((p) => p + 1)}>Next</button>
        </div>
      )}

      {/* Detail Modal */}
      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" role="dialog" aria-modal="true">
          <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-xl border border-line bg-panel p-6 space-y-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-2xl">{selected.name}</h2>
                <p className="text-sm text-muted">{selected.category.replace(/_/g, " ")} · {selected.difficulty} · {selected.equipment.join(", ")}</p>
              </div>
              <button type="button" aria-label="Close detail" className="btn-secondary" onClick={() => setSelected(null)}><X size={16} /></button>
            </div>
            <p className="text-slate-300">{selected.description}</p>
            <div>
              <h3 className="font-bold text-cyan mb-1">Instructions</h3>
              <ol className="list-decimal pl-5 space-y-1 text-sm text-slate-200">
                {selected.instructions.map((step, i) => <li key={i}>{step}</li>)}
              </ol>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 text-sm">
              <div className="rounded-lg bg-night p-3">
                <p className="font-bold text-muted">Primary Muscles</p>
                <p>{selected.primary_muscle_groups.join(", ")}</p>
              </div>
              <div className="rounded-lg bg-night p-3">
                <p className="font-bold text-muted">Secondary Muscles</p>
                <p>{selected.secondary_muscle_groups.join(", ") || "—"}</p>
              </div>
            </div>
            {selected.training_recommendations && (
              <p className="text-sm text-slate-300"><strong className="text-good">Prescription guide:</strong> {selected.training_recommendations}</p>
            )}
            {(selected.safety_considerations.length > 0 || selected.contraindication_notes.length > 0) && (
              <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-sm space-y-1">
                <p className="flex items-center gap-1 font-bold text-amber-300"><ShieldAlert size={15} /> Safety Guidance</p>
                {[...selected.safety_considerations, ...selected.contraindication_notes].map((n, i) => <p key={i} className="text-amber-100/90">• {n}</p>)}
              </div>
            )}
            {selected.related_exercises && selected.related_exercises.length > 0 && (
              <div>
                <p className="font-bold text-sm text-muted mb-2">Related Exercises</p>
                <div className="flex flex-wrap gap-2">
                  {selected.related_exercises.map((rel) => (
                    <button key={rel.exercise_id} type="button" onClick={() => openDetail(rel.exercise_id)} className="rounded-md border border-line bg-night px-3 py-1.5 text-sm hover:border-cyan">
                      {rel.name}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Create Exercise Modal (Admin/Coach) */}
      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" role="dialog" aria-modal="true">
          <form onSubmit={handleCreate} className="w-full max-w-lg rounded-xl border border-line bg-panel p-6 space-y-3">
            <div className="flex items-center justify-between">
              <h2>New Exercise</h2>
              <button type="button" className="btn-secondary" onClick={() => setShowCreate(false)}><X size={16} /></button>
            </div>
            <input required placeholder="Exercise name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="w-full rounded-md border border-edge bg-night px-3" />
            <textarea required placeholder="Description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="w-full rounded-md border border-edge bg-night px-3 py-2" />
            <div className="grid grid-cols-2 gap-2">
              <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                {CATEGORIES.filter(Boolean).map((c) => <option key={c} value={c}>{c.replace(/_/g, " ")}</option>)}
              </select>
              <select value={form.difficulty} onChange={(e) => setForm({ ...form, difficulty: e.target.value })}>
                {DIFFICULTIES.filter(Boolean).map((d) => <option key={d} value={d}>{d}</option>)}
              </select>
            </div>
            <input placeholder="Primary muscles (comma-separated)" value={form.muscle} onChange={(e) => setForm({ ...form, muscle: e.target.value })} className="w-full rounded-md border border-edge bg-night px-3" />
            <input placeholder="Equipment (comma-separated)" value={form.equipment} onChange={(e) => setForm({ ...form, equipment: e.target.value })} className="w-full rounded-md border border-edge bg-night px-3" />
            <textarea required placeholder="First instruction step" value={form.instruction} onChange={(e) => setForm({ ...form, instruction: e.target.value })} className="w-full rounded-md border border-edge bg-night px-3 py-2" />
            <button type="submit" className="btn-primary w-full">Save Exercise</button>
          </form>
        </div>
      )}
    </div>
  );
}
