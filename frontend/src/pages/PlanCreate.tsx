import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Sparkles } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { Empty, ErrorNote, PageHeader } from "../components/ui";
import type { TrainingPlan } from "../types/training";

export function PlanCreate() {
  const { authFetch, user } = useAuth();
  const navigate = useNavigate();
  const [title, setTitle] = useState("");
  const [primaryGoal, setPrimaryGoal] = useState("strength");
  const [durationWeeks, setDurationWeeks] = useState(4);
  const [daysPerWeek, setDaysPerWeek] = useState(3);
  const [sessionMinutes, setSessionMinutes] = useState(45);
  const [strategy, setStrategy] = useState("");
  const [recovery, setRecovery] = useState("normal");
  const [instructions, setInstructions] = useState("");
  const [preview, setPreview] = useState<Partial<TrainingPlan> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  if (!user) return <Empty>Please <Link to="/login" className="link">sign in</Link> to generate a training plan.</Empty>;

  const generate = async (previewOnly: boolean) => {
    setBusy(true);
    setError("");
    try {
      const r = await authFetch("/api/v1/training/plans/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: title || undefined,
          primary_goal: primaryGoal,
          duration_weeks: durationWeeks,
          days_per_week: daysPerWeek,
          session_duration_minutes: sessionMinutes,
          periodization_strategy: strategy || undefined,
          recovery_status: recovery,
          coach_instructions: instructions || undefined,
          preview_only: previewOnly,
        }),
      });
      if (!r.ok) {
        const b = await r.json().catch(() => null);
        throw new Error(typeof b?.detail === "string" ? b.detail : `HTTP ${r.status}`);
      }
      const data = await r.json();
      if (previewOnly) {
        setPreview(data.plan);
      } else {
        // Activate newly saved plan and navigate
        await authFetch(`/api/v1/training/plans/${data.plan_id}/activate`, { method: "POST" });
        navigate("/training/plans");
      }
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Plan generation failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader title="Generate Training Plan">
        Uses your athlete profile, assessments, equipment, and restrictions automatically. Preview before saving.
      </PageHeader>
      {error && <ErrorNote>{error}</ErrorNote>}

      <div className="card space-y-4">
        <div className="grid gap-3 md:grid-cols-2">
          <label className="flex flex-col text-sm text-muted">Plan Title (optional)
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Auto-generated if blank" className="rounded-md border border-edge bg-night px-3 text-slate-100" />
          </label>
          <label className="flex flex-col text-sm text-muted">Primary Goal
            <select value={primaryGoal} onChange={(e) => setPrimaryGoal(e.target.value)}>
              <option value="strength">Strength Development</option>
              <option value="hypertrophy">Muscle Hypertrophy</option>
              <option value="general_fitness">General Fitness</option>
              <option value="endurance">Endurance</option>
              <option value="speed">Speed</option>
              <option value="power">Power</option>
              <option value="mobility">Mobility</option>
              <option value="athletic_conditioning">Athletic Conditioning</option>
              <option value="sport_specific">Sport-Specific Performance</option>
              <option value="gpp">General Physical Preparation (GPP)</option>
            </select>
          </label>
          <label className="flex flex-col text-sm text-muted">Duration
            <select value={durationWeeks} onChange={(e) => setDurationWeeks(Number(e.target.value))}>
              <option value={4}>4 weeks</option>
              <option value={6}>6 weeks</option>
              <option value={8}>8 weeks</option>
              <option value={12}>12 weeks</option>
            </select>
          </label>
          <label className="flex flex-col text-sm text-muted">Training Days / Week
            <select value={daysPerWeek} onChange={(e) => setDaysPerWeek(Number(e.target.value))}>
              {[2, 3, 4, 5, 6].map((n) => <option key={n} value={n}>{n} days/week</option>)}
            </select>
          </label>
          <label className="flex flex-col text-sm text-muted">Session Duration (minutes)
            <input type="number" min={15} max={180} value={sessionMinutes} onChange={(e) => setSessionMinutes(Number(e.target.value) || 45)} className="rounded-md border border-edge bg-night px-3 text-slate-100" />
          </label>
          <label className="flex flex-col text-sm text-muted">Periodization Strategy
            <select value={strategy} onChange={(e) => setStrategy(e.target.value)}>
              <option value="">Auto-select (recommended)</option>
              <option value="linear">Linear Progression</option>
              <option value="undulating">Undulating Progression</option>
              <option value="block">Block Periodization</option>
            </select>
          </label>
          <label className="flex flex-col text-sm text-muted">Current Recovery Status
            <select value={recovery} onChange={(e) => setRecovery(e.target.value)}>
              <option value="fresh">Fresh / Ready</option>
              <option value="normal">Normal</option>
              <option value="fatigued">Fatigued</option>
              <option value="recovering">Recovering</option>
            </select>
          </label>
        </div>
        <label className="flex flex-col text-sm text-muted">Coach / Personal Notes (optional)
          <textarea value={instructions} onChange={(e) => setInstructions(e.target.value)} placeholder="Any focus areas or scheduling preferences…" className="rounded-md border border-edge bg-night px-3 py-2 text-slate-100" />
        </label>

        <div className="flex flex-wrap gap-2">
          <button type="button" disabled={busy} onClick={() => generate(true)} className="btn-secondary">
            {busy ? "Generating…" : "Preview Plan"}
          </button>
          <button type="button" disabled={busy} onClick={() => generate(false)} className="btn-primary">
            <Sparkles size={16} /> {busy ? "Generating…" : "Generate & Activate Plan"}
          </button>
        </div>
      </div>

      {preview && (
        <section className="card space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-2xl">{preview.title}</h2>
              <p className="text-sm text-muted">
                {preview.duration_weeks}w · {preview.days_per_week} days/wk · {preview.periodization_strategy} · mode: {preview.generation_mode}
              </p>
            </div>
            <button type="button" disabled={busy} onClick={() => generate(false)} className="btn-primary">Save & Activate</button>
          </div>
          <div className="grid gap-2 md:grid-cols-3">
            {preview.weekly_schedule?.map((d) => (
              <div key={d.day_of_week} className="rounded-lg border border-line bg-night p-3 text-sm">
                <p className="font-bold">{d.day_label}: {d.title}</p>
                {d.is_recovery_day ? (
                  <p className="text-xs text-muted">Rest / Active recovery</p>
                ) : (
                  <ul className="mt-1 space-y-0.5 text-xs text-slate-300">
                    {d.exercises.map((ex, i) => <li key={i}>• {ex.exercise_name ?? ex.exercise_id} ({ex.sets ? `${ex.sets}×${ex.reps ?? "—"}` : `${ex.duration_seconds ?? 0}s`})</li>)}
                  </ul>
                )}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
