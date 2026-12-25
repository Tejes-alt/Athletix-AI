import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Check, Pause, Play, SkipForward, Timer, Trophy } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { Empty, ErrorNote, Loading, PageHeader } from "../components/ui";
import type { SessionSet, TrainingSession } from "../types/training";

export function ActiveWorkout() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const { authFetch, user } = useAuth();
  const [session, setSession] = useState<TrainingSession | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [restLeft, setRestLeft] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [fatigue, setFatigue] = useState(3);
  const [recovery, setRecovery] = useState(3);
  const [pain, setPain] = useState(false);
  const [painNotes, setPainNotes] = useState("");
  const [showFinish, setShowFinish] = useState(false);
  const [finishing, setFinishing] = useState(false);
  const [setDraft, setSetDraft] = useState<Record<string, { reps: string; weight: string; rpe: string }>>({});
  const timerRef = useRef<number | null>(null);

  const load = () => {
    if (!sessionId) return;
    setLoading(true);
    authFetch(`/api/v1/training/sessions/${sessionId}`)
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((d: TrainingSession) => {
        setSession(d);
        setElapsed(d.elapsed_seconds || 0);
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (user && sessionId) load();
    else setLoading(false);
  }, [user, sessionId]);

  useEffect(() => {
    if (!session || session.status !== "in_progress") return;
    timerRef.current = window.setInterval(() => {
      setElapsed((e) => e + 1);
      setRestLeft((r) => (r > 0 ? r - 1 : 0));
    }, 1000);
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current);
    };
  }, [session?.status]);

  const fmtTime = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;

  const logSet = async (exId: string, setNum: number, plannedReps?: number | null, plannedWeight?: number | null, restSec = 60) => {
    const key = `${exId}-${setNum}`;
    const dr = setDraft[key] || { reps: String(plannedReps ?? 8), weight: String(plannedWeight ?? 0), rpe: "7" };
    const r = await authFetch(`/api/v1/training/sessions/${sessionId}/sets`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        exercise_id: exId,
        set_number: setNum,
        planned_reps: plannedReps ?? undefined,
        actual_reps: Number(dr.reps) || 0,
        planned_weight_kg: plannedWeight ?? undefined,
        actual_weight_kg: Number(dr.weight) || 0,
        rpe: dr.rpe ? Number(dr.rpe) : undefined,
        completed: true,
      }),
    });
    if (r.ok) {
      const saved: SessionSet = await r.json();
      setSession((prev) => {
        if (!prev) return prev;
        const others = (prev.sets || []).filter((s) => !(s.exercise_id === exId && s.set_number === setNum));
        return { ...prev, sets: [...others, saved] };
      });
      setRestLeft(restSec);
    } else {
      setError(`Could not save set (HTTP ${r.status})`);
    }
  };

  const togglePause = async () => {
    if (!session) return;
    const action = session.status === "paused" ? "resume" : "pause";
    const r = await authFetch(`/api/v1/training/sessions/${session.session_id}/${action}`, { method: "POST" });
    if (r.ok) setSession(await r.json());
  };

  const finishWorkout = async () => {
    if (!session) return;
    setFinishing(true);
    try {
      const r = await authFetch(`/api/v1/training/sessions/${session.session_id}/complete`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          fatigue_score: fatigue,
          recovery_score: recovery,
          pain_reported: pain,
          pain_notes: pain ? painNotes : undefined,
          elapsed_seconds: elapsed,
        }),
      });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      setSession(await r.json());
      setShowFinish(false);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Could not complete session");
    } finally {
      setFinishing(false);
    }
  };

  if (!user) return <Empty>Please <Link to="/login" className="link">sign in</Link> to run a workout.</Empty>;
  if (loading) return <Loading>Loading workout session…</Loading>;
  if (!session) return <ErrorNote onRetry={load}>{error || "Session not found"}</ErrorNote>;

  const isCompleted = session.status === "completed";

  return (
    <div className="space-y-6">
      <PageHeader
        title={session.title}
        actions={
          !isCompleted ? (
            <>
              <button type="button" onClick={togglePause} className="btn-secondary">
                {session.status === "paused" ? <><Play size={16} /> Resume</> : <><Pause size={16} /> Pause</>}
              </button>
              <button type="button" onClick={() => setShowFinish(true)} className="btn-primary">
                <Check size={16} /> Finish Workout
              </button>
            </>
          ) : (
            <Link to="/training/recommendations" className="btn-primary">Review Adaptations →</Link>
          )
        }
      >
        Status: <span className="font-bold text-cyan">{session.status.replace(/_/g, " ")}</span> · Elapsed: <span className="font-mono">{fmtTime(elapsed)}</span>
      </PageHeader>

      {error && <ErrorNote onRetry={load}>{error}</ErrorNote>}

      {/* Rest Timer Banner */}
      {!isCompleted && restLeft > 0 && (
        <div className="card flex items-center justify-between border-cyan bg-cyan/10">
          <div className="flex items-center gap-2 font-bold text-cyan">
            <Timer size={18} /> Rest Timer: <span className="font-mono text-xl">{fmtTime(restLeft)}</span>
          </div>
          <div className="flex gap-2">
            <button type="button" className="btn-secondary text-sm" onClick={() => setRestLeft((r) => r + 15)}>+15s</button>
            <button type="button" className="btn-secondary text-sm" onClick={() => setRestLeft(0)}><SkipForward size={14} /> Skip</button>
          </div>
        </div>
      )}

      {/* Completed Session Summary */}
      {isCompleted && session.summary && (
        <section className="card border-good space-y-4">
          <h2 className="flex items-center gap-2 text-2xl text-good"><Trophy size={22} /> Session Complete</h2>
          <div className="grid gap-3 sm:grid-cols-4">
            <div className="rounded-lg bg-night p-3">
              <p className="text-xs text-muted">Duration</p>
              <p className="font-display text-2xl font-semibold">{fmtTime(session.summary.duration_seconds)}</p>
            </div>
            <div className="rounded-lg bg-night p-3">
              <p className="text-xs text-muted">Total Volume</p>
              <p className="font-display text-2xl font-semibold">{Math.round(session.summary.total_volume_kg)} kg</p>
            </div>
            <div className="rounded-lg bg-night p-3">
              <p className="text-xs text-muted">Completion</p>
              <p className="font-display text-2xl font-semibold text-cyan">{session.summary.completion_percentage}%</p>
            </div>
            <div className="rounded-lg bg-night p-3">
              <p className="text-xs text-muted">New PRs</p>
              <p className="font-display text-2xl font-semibold text-violet">{session.summary.personal_records_count}</p>
            </div>
          </div>
        </section>
      )}

      {/* Exercise Cards */}
      <div className="space-y-4">
        {session.exercises.map((ex, idx) => {
          const plannedSets = ex.sets || 1;
          return (
            <div key={`${ex.exercise_id}-${idx}`} className="card space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-xl">{idx + 1}. {ex.exercise_name ?? ex.exercise_id}</h2>
                <span className="text-sm text-muted">
                  Target: {plannedSets}×{ex.reps ?? `${ex.duration_seconds ?? 0}s`}
                  {ex.weight_kg ? ` @ ${ex.weight_kg} kg` : ""} · Rest {ex.rest_seconds}s
                </span>
              </div>
              <div className="space-y-2">
                {Array.from({ length: plannedSets }).map((_, sIdx) => {
                  const setNum = sIdx + 1;
                  const saved = (session.sets || []).find((s) => s.exercise_id === ex.exercise_id && s.set_number === setNum);
                  const key = `${ex.exercise_id}-${setNum}`;
                  const draft = setDraft[key] || {
                    reps: String(saved?.actual_reps ?? ex.reps ?? 8),
                    weight: String(saved?.actual_weight_kg ?? ex.weight_kg ?? 0),
                    rpe: String(saved?.rpe ?? 7),
                  };
                  return (
                    <div key={key} className={`grid grid-cols-2 sm:grid-cols-5 gap-2 items-end rounded-lg border p-2.5 text-sm ${saved?.completed ? "border-good/50 bg-good/5" : "border-line bg-night"}`}>
                      <div className="font-bold self-center">Set {setNum}</div>
                      <label className="flex flex-col text-xs text-muted">Reps
                        <input
                          type="number" min={0} disabled={isCompleted}
                          value={draft.reps}
                          onChange={(e) => setSetDraft({ ...setDraft, [key]: { ...draft, reps: e.target.value } })}
                          className="rounded border border-edge bg-panel px-2 text-slate-100"
                        />
                      </label>
                      <label className="flex flex-col text-xs text-muted">Weight (kg)
                        <input
                          type="number" min={0} step="0.5" disabled={isCompleted}
                          value={draft.weight}
                          onChange={(e) => setSetDraft({ ...setDraft, [key]: { ...draft, weight: e.target.value } })}
                          className="rounded border border-edge bg-panel px-2 text-slate-100"
                        />
                      </label>
                      <label className="flex flex-col text-xs text-muted">RPE (1–10)
                        <input
                          type="number" min={1} max={10} step="0.5" disabled={isCompleted}
                          value={draft.rpe}
                          onChange={(e) => setSetDraft({ ...setDraft, [key]: { ...draft, rpe: e.target.value } })}
                          className="rounded border border-edge bg-panel px-2 text-slate-100"
                        />
                      </label>
                      {!isCompleted && (
                        <button type="button" onClick={() => logSet(ex.exercise_id, setNum, ex.reps, ex.weight_kg, ex.rest_seconds)} className={saved?.completed ? "btn-secondary text-good" : "btn-primary"}>
                          <Check size={14} /> {saved?.completed ? "Update" : "Log"}
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      {/* Finish Feedback Modal */}
      {showFinish && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4" role="dialog" aria-modal="true">
          <div className="w-full max-w-md rounded-xl border border-line bg-panel p-6 space-y-4">
            <h2 className="text-2xl">Complete Workout</h2>
            <label className="flex flex-col text-sm text-muted">Fatigue Level (1 = fresh, 5 = exhausted)
              <input type="range" min={1} max={5} value={fatigue} onChange={(e) => setFatigue(Number(e.target.value))} />
              <span className="text-slate-200 font-bold">{fatigue} / 5</span>
            </label>
            <label className="flex flex-col text-sm text-muted">Recovery Readiness (1 = poor, 5 = great)
              <input type="range" min={1} max={5} value={recovery} onChange={(e) => setRecovery(Number(e.target.value))} />
              <span className="text-slate-200 font-bold">{recovery} / 5</span>
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={pain} onChange={(e) => setPain(e.target.checked)} className="min-h-0 h-4 w-4" />
              I experienced sharp pain or concerning discomfort
            </label>
            {pain && (
              <textarea placeholder="Briefly describe where/when (for safety flag only, not medical diagnosis)" value={painNotes} onChange={(e) => setPainNotes(e.target.value)} className="w-full rounded-md border border-edge bg-night px-3 py-2" />
            )}
            <div className="flex gap-2">
              <button type="button" disabled={finishing} onClick={finishWorkout} className="btn-primary flex-1">{finishing ? "Saving…" : "Complete & Analyze"}</button>
              <button type="button" onClick={() => setShowFinish(false)} className="btn-secondary">Cancel</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
