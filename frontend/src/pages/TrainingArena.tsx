import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Calendar,
  ChevronRight,
  ClipboardList,
  Clock,
  Dumbbell,
  Flame,
  HeartPulse,
  Play,
  Sparkles,
  Zap,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  AuthGate,
  Badge,
  Empty,
  ErrorNote,
  KpiCard,
  Loading,
  PageHeader,
  ProgressBar,
} from "../components/ui";
import type { PlanWorkoutDay, TrainingPlan, TrainingSession } from "../types/training";

type Overview = {
  period_days: number;
  completed_sessions: number;
  total_volume_kg: number;
  avg_completion_percentage: number;
  current_streak_days: number;
  pending_recommendations: number;
  personal_records_count: number;
  active_plan: TrainingPlan | null;
  today_workout: PlanWorkoutDay | null;
  recent_sessions: TrainingSession[];
};

const FILTERS = ["All sessions", "Strength", "Speed", "Recovery"] as const;
type FilterKey = (typeof FILTERS)[number];

function classifyDay(day: PlanWorkoutDay): "Strength" | "Speed" | "Recovery" {
  if (day.is_recovery_day) return "Recovery";
  const focus = (day.focus || "").toLowerCase();
  if (focus === "strength" || focus === "hypertrophy") return "Strength";
  if (focus === "speed" || focus === "sprint" || focus === "acceleration") return "Speed";
  if (focus === "recovery" || focus === "mobility") return "Recovery";
  const text = `${day.title} ${day.focus}`.toLowerCase();
  if (text.includes("speed") || text.includes("sprint") || text.includes("accel")) return "Speed";
  if (text.includes("recover") || text.includes("mobility") || text.includes("reset")) return "Recovery";
  return "Strength";
}

export function TrainingArena() {
  const { authFetch, user, loading: authLoading } = useAuth();
  const navigate = useNavigate();
  const [data, setData] = useState<Overview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [starting, setStarting] = useState<number | null>(null);
  const [filter, setFilter] = useState<FilterKey>("All sessions");

  const load = () => {
    setLoading(true);
    setError("");
    authFetch("/api/v1/training/analytics/overview?days=30")
      .then(async (r) => {
        if (!r.ok) throw new Error(r.status === 401 ? "Please sign in to access the Training Arena." : `HTTP ${r.status}`);
        return r.json();
      })
      .then(setData)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (authLoading) return;
    if (!user) {
      setLoading(false);
      return;
    }
    load();
  }, [authLoading, user]);

  const startDay = async (dayOfWeek?: number) => {
    if (!data?.active_plan) return;
    setStarting(dayOfWeek ?? -1);
    setError("");
    try {
      const r = await authFetch("/api/v1/training/sessions/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          plan_id: data.active_plan.plan_id,
          day_of_week: dayOfWeek,
        }),
      });
      if (!r.ok) throw new Error(`Could not start session (HTTP ${r.status})`);
      const ses = await r.json();
      navigate(`/training/session/${ses.session_id}`);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to start session");
    } finally {
      setStarting(null);
    }
  };

  const scheduleDays = data?.active_plan?.weekly_schedule ?? [];
  const filteredDays = useMemo(() => {
    if (filter === "All sessions") return scheduleDays;
    return scheduleDays.filter((d) => classifyDay(d) === filter);
  }, [scheduleDays, filter]);

  const completedCount = data?.recent_sessions?.filter((s) => s.status === "completed").length ?? 0;

  if (authLoading || loading) return <Loading>Loading Training Arena…</Loading>;
  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Training Block / 01" title="Training Arena">
          Personalized workouts, periodized training plans, active tracking, and adaptive progression.
        </PageHeader>
        <AuthGate
          title="Sign in to open your Training Arena"
          description="Your workouts, periodized blocks, set tracking, and adaptive recommendations are tied to your athlete account."
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Training Block / 01"
        title="Training Arena"
        actions={
          <>
            <Link to="/training/plans/create" className="btn-primary">
              <Sparkles size={15} aria-hidden="true" />
              Generate Plan
            </Link>
            <Link to="/training/workouts/new" className="btn-secondary">
              <Dumbbell size={15} aria-hidden="true" />
              Workout Builder
            </Link>
          </>
        }
      >
        Your central workspace for sprint/strength blocks, execution tracking, and adaptive progression.
      </PageHeader>

      {error && <ErrorNote onRetry={load}>{error}</ErrorNote>}

      {/* Active Plan Banner matching approved Figma */}
      <section className="card flex flex-wrap items-center justify-between gap-6">
        <div className="space-y-1 min-w-0">
          <p className="font-mono text-[10.5px] uppercase tracking-[0.16em] text-muted">Current Plan</p>
          <h2 className="font-display text-2xl font-semibold text-ink">
            {data?.active_plan?.title ?? "No active training plan"}
          </h2>
          {data?.active_plan && (
            <p className="text-xs text-muted">
              {data.active_plan.duration_weeks} weeks · {data.active_plan.days_per_week} days/week · {data.active_plan.periodization_strategy}
            </p>
          )}
        </div>
        <div className="w-full max-w-xs space-y-2">
          <div className="flex items-center justify-between font-mono text-xs text-muted">
            <span>Weekly adherence</span>
            <span className="text-ink tabular-nums">
              {completedCount} / {Math.max(1, data?.active_plan?.days_per_week ?? scheduleDays.length)} complete
            </span>
          </div>
          <ProgressBar
            value={completedCount}
            max={Math.max(1, data?.active_plan?.days_per_week ?? scheduleDays.length)}
            tone="lime"
            label="Plan weekly completion"
          />
        </div>
      </section>

      {/* Filter Pills matching Figma */}
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Session category filter">
        {FILTERS.map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={filter === key}
            onClick={() => setFilter(key)}
            className={`min-h-[2.4rem] rounded-xl px-4 text-xs font-medium transition-all ${
              filter === key ? "obs-pill-active" : "obs-pill"
            }`}
          >
            {key}
          </button>
        ))}
      </div>

      {/* Scheduled Session Cards Grid (Figma layout) */}
      {data?.active_plan ? (
        filteredDays.length === 0 ? (
          <Empty icon={Calendar}>No sessions match the &ldquo;{filter}&rdquo; filter in this plan.</Empty>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {filteredDays.map((day) => {
              const cat = classifyDay(day);
              const Icon = cat === "Speed" ? Zap : cat === "Recovery" ? HeartPulse : Dumbbell;
              const loadLabel = cat === "Speed" ? "HIGH LOAD" : cat === "Recovery" ? "LOW LOAD" : "MODERATE LOAD";
              return (
                <article
                  key={`${day.day_of_week}-${day.title}`}
                  className="flex flex-col justify-between gap-5 rounded-card border border-line bg-surface p-5 shadow-panel transition-colors hover:border-edge"
                >
                  <div className="space-y-3">
                    <div className="flex items-center justify-between">
                      <span className={`inline-flex h-9 w-9 items-center justify-center rounded-xl border ${
                        cat === "Recovery"
                          ? "border-cyan/25 bg-cyan-soft text-cyan"
                          : "border-lime/25 bg-lime-soft text-lime"
                      }`}>
                        <Icon size={17} aria-hidden="true" />
                      </span>
                      <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted">{day.day_label}</span>
                    </div>

                    <div className="space-y-1">
                      <p className="font-mono text-[10.5px] uppercase tracking-[0.14em] text-muted">
                        {cat} · {loadLabel}
                      </p>
                      <h3 className="font-display text-lg font-semibold text-ink">{day.title}</h3>
                      <p className="inline-flex items-center gap-1.5 font-mono text-xs text-muted">
                        <Clock size={12} aria-hidden="true" />
                        {day.estimated_minutes} min · {day.is_recovery_day ? "Recovery" : `${day.exercises.length} ${day.exercises.length === 1 ? "exercise" : "exercises"}`}
                      </p>
                    </div>
                  </div>

                  <button
                    type="button"
                    disabled={starting !== null}
                    onClick={() => startDay(day.is_recovery_day ? undefined : day.day_of_week)}
                    className="btn-secondary w-full justify-between"
                  >
                    <span>{starting === day.day_of_week ? "Starting…" : day.is_recovery_day ? "Start next session" : "Start workout"}</span>
                    <Play size={14} className="text-lime" aria-hidden="true" />
                  </button>
                </article>
              );
            })}
          </div>
        )
      ) : (
        <Empty icon={ClipboardList} title="No active plan yet">
          Generate a periodized plan tailored to your goals in{" "}
          <Link to="/training/plans/create" className="link">
            Generate Plan
          </Link>{" "}
          or build a custom session in{" "}
          <Link to="/training/workouts/new" className="link">
            Workout Builder
          </Link>
          .
        </Empty>
      )}

      {/* Telemetry KPI Strip */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard label="Sessions (30d)" value={data?.completed_sessions ?? 0} icon={Activity} accent="lime" />
        <KpiCard
          label="Total Volume (30d)"
          value={Math.round(data?.total_volume_kg ?? 0).toLocaleString()}
          unit="kg"
          icon={Dumbbell}
          accent="cyan"
        />
        <KpiCard
          label="Current Streak"
          value={data?.current_streak_days ?? 0}
          unit="days"
          icon={Flame}
          accent="lime"
        />
        <KpiCard
          label="Pending Adaptations"
          value={data?.pending_recommendations ?? 0}
          icon={Zap}
          accent="cyan"
        />
      </div>

      {/* Sub-module Navigation Tiles */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Link to="/training/exercises" className="card-interactive flex items-center justify-between gap-2">
          <div>
            <p className="font-display text-sm font-semibold text-ink">Exercise Library</p>
            <p className="text-xs text-muted">Search, filter &amp; safety notes</p>
          </div>
          <ChevronRight size={15} className="text-muted" aria-hidden="true" />
        </Link>
        <Link to="/training/plans" className="card-interactive flex items-center justify-between gap-2">
          <div>
            <p className="font-display text-sm font-semibold text-ink">Training Plans</p>
            <p className="text-xs text-muted">Phases, schedule &amp; versions</p>
          </div>
          <ChevronRight size={15} className="text-muted" aria-hidden="true" />
        </Link>
        <Link to="/training/recommendations" className="card-interactive flex items-center justify-between gap-2">
          <div>
            <p className="font-display text-sm font-semibold text-ink">Adaptive Engine</p>
            <p className="text-xs text-muted">{data?.pending_recommendations ?? 0} pending recommendations</p>
          </div>
          <ChevronRight size={15} className="text-muted" aria-hidden="true" />
        </Link>
        <Link to="/training/analytics" className="card-interactive flex items-center justify-between gap-2">
          <div>
            <p className="font-display text-sm font-semibold text-ink">Training Analytics</p>
            <p className="text-xs text-muted">Volume, PRs &amp; adherence</p>
          </div>
          <ChevronRight size={15} className="text-muted" aria-hidden="true" />
        </Link>
      </div>

      {/* Recent Completed Sessions */}
      <section className="card space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 font-display text-lg font-semibold">
            <BarChart3 size={17} className="text-lime" aria-hidden="true" />
            Recent Completed Sessions
          </h2>
          {data?.personal_records_count ? <Badge tone="lime">{data.personal_records_count} PRs</Badge> : null}
        </div>
        {data?.recent_sessions?.length ? (
          <ul className="divide-y divide-line/80">
            {data.recent_sessions.map((s) => (
              <li key={s.session_id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-sm">
                <div>
                  <Link to={`/training/session/${s.session_id}`} className="font-medium text-ink hover:text-lime">
                    {s.title}
                  </Link>
                  <p className="font-mono text-xs text-muted">{s.completed_at?.slice(0, 10) ?? ""}</p>
                </div>
                <div className="text-right">
                  <p className="font-mono text-sm font-medium text-ink tabular-nums">
                    {Math.round(s.summary?.total_volume_kg ?? 0).toLocaleString()} kg
                  </p>
                  <p className="font-mono text-[11px] text-lime">{s.summary?.completion_percentage ?? 0}% done</p>
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <Empty>No completed workouts recorded yet.</Empty>
        )}
      </section>
    </div>
  );
}
