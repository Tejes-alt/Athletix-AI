import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  Bot,
  Calendar,
  Dumbbell,
  HeartPulse,
  Sparkles,
  Target,
  TrendingUp,
  Video,
  Zap,
} from "lucide-react";
import heroSprinter from "../assets/hero-sprinter.jpg";
import { useAuth } from "../context/AuthContext";
import { useApi } from "../services/useApi";
import type { Health, Sport } from "../types/api";
import { Badge, Empty, ErrorNote, Eyebrow, KpiCard, Loading, PageHeader, ProgressBar } from "../components/ui";

type Assessment = {
  assessment_id: string;
  created_at: string;
  status: string;
  confidence: number;
  angles: Record<string, number | null>;
};

type EvolutionOverview = {
  overall_performance_score: number | null;
  confidence: string;
  completed_sessions: number;
  total_volume_kg: number;
  streak_days: number;
  digital_twin_version: number;
  milestones: { milestone_key: string; title: string; description: string; achieved_at: string }[];
  highlights: string[];
};

type Readiness = {
  score_0_100: number | null;
  label: string;
  data_freshness: string;
};

type Goal = {
  goal_id: string;
  title: string;
  progress_percentage: number;
  current_value: number;
  target_value: number;
  unit: string;
  status: string;
};

const words = (s: string) => s.replace(/_/g, " ");
const services: Record<string, string> = { mongodb: "MongoDB", chromadb: "ChromaDB" };

const RANGES = [
  { key: "7d", label: "Last 7 days" },
  { key: "30d", label: "Last 30 days" },
  { key: "90d", label: "Last 90 days" },
] as const;

export function Dashboard() {
  const { user, authFetch } = useAuth();
  const [range, setRange] = useState<string>("7d");
  const history = useApi<Assessment[]>("/api/v1/analysis/history");
  const sports = useApi<Sport[]>("/api/v1/sports");
  const health = useApi<Health>("/health");

  const [evo, setEvo] = useState<EvolutionOverview | null>(null);
  const [readiness, setReadiness] = useState<Readiness | null>(null);
  const [goals, setGoals] = useState<Goal[]>([]);

  useEffect(() => {
    if (!user) {
      setEvo(null);
      setReadiness(null);
      setGoals([]);
      return;
    }
    let alive = true;
    Promise.all([
      authFetch(`/api/v1/evolution/overview?range=${range}`).then((r) => (r.ok ? r.json() : null)),
      authFetch("/api/v1/recovery/readiness").then((r) => (r.ok ? r.json() : null)),
      authFetch("/api/v1/evolution/goals").then((r) => (r.ok ? r.json() : null)),
    ])
      .then(([e, rd, g]) => {
        if (!alive) return;
        setEvo(e);
        setReadiness(rd);
        setGoals(Array.isArray(g?.items) ? g.items : []);
      })
      .catch(() => null);
    return () => {
      alive = false;
    };
  }, [user, range, authFetch]);

  const all = [...(history.data ?? [])].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
  const last = all[0];
  const firstName = user?.full_name?.trim().split(/\s+/)[0];

  const movementQuality = last ? Math.round(last.confidence * 100) : null;

  return (
    <div className="space-y-6">
      {/* Header matching approved Figma */}
      <PageHeader
        eyebrow="Performance Overview"
        title={firstName ? `Welcome back, ${firstName}.` : "Welcome back."}
        actions={
          <div className="flex flex-wrap items-center gap-2.5">
            <label className="relative inline-flex items-center">
              <Calendar size={14} className="pointer-events-none absolute left-3 text-muted" aria-hidden="true" />
              <select
                aria-label="Date range"
                value={range}
                onChange={(e) => setRange(e.target.value)}
                className="min-h-[2.6rem] rounded-xl border border-line bg-surface pl-9 pr-4 text-xs font-medium text-ink"
              >
                {RANGES.map((r) => (
                  <option key={r.key} value={r.key}>
                    {r.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
        }
      >
        Here&apos;s what&apos;s happening with your performance today.
      </PageHeader>

      {/* Hero Banner matching approved Figma */}
      <section
        aria-label="Motion intelligence showcase"
        className="relative overflow-hidden rounded-panel border border-line bg-obsidian min-h-[290px] md:min-h-[340px] flex items-center"
      >
        <img
          src={heroSprinter}
          alt="Track sprinter captured mid-stride for biomechanical pose tracking"
          className="pointer-events-none absolute inset-0 h-full w-full object-cover object-[78%_30%] opacity-90"
        />
        {/* Left legibility scrim */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 bg-gradient-to-r from-[#090B0F] via-[#090B0F]/85 to-transparent md:via-[#090B0F]/65"
        />
        {/* Subtle technical framing reticles (stays exact at every viewport aspect ratio) */}
        <svg
          aria-hidden="true"
          viewBox="0 0 1200 420"
          preserveAspectRatio="none"
          className="pointer-events-none absolute inset-0 h-full w-full opacity-45 hidden sm:block"
        >
          <g stroke="#C6F36A" strokeWidth="1" opacity="0.32">
            <line x1="680" y1="0" x2="680" y2="420" strokeDasharray="3 8" />
            <line x1="940" y1="0" x2="940" y2="420" strokeDasharray="3 8" />
            <line x1="560" y1="210" x2="1200" y2="210" strokeDasharray="3 8" />
          </g>
          <g stroke="#C6F36A" strokeWidth="1.5" fill="none" opacity="0.55">
            <path d="M 650 54 L 650 38 L 666 38" />
            <path d="M 1146 38 L 1162 38 L 1162 54" />
            <path d="M 650 366 L 650 382 L 666 382" />
            <path d="M 1146 382 L 1162 382 L 1162 366" />
          </g>
        </svg>

        {/* Left Hero Copy */}
        <div className="relative z-10 max-w-xl space-y-5 p-6 md:p-10 lg:p-12">
          <Badge tone="lime">
            <span className="h-1.5 w-1.5 rounded-full bg-lime" aria-hidden="true" />
            Motion Intelligence
          </Badge>

          <h2 className="font-display text-3xl font-bold leading-[1.08] tracking-[-0.03em] text-ink md:text-[2.75rem]">
            Understand Your
            <br />
            Movement.
            <br />
            <span className="text-lime">
              Engineer Your
              <br />
              Performance.
            </span>
          </h2>

          <p className="max-w-md text-sm leading-relaxed text-slate-300 md:text-[0.9375rem]">
            AI-powered biomechanics and training intelligence built for athletes who measure what matters.
          </p>

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <Link to="/biomechanics" className="btn-primary px-5">
              Explore Biomechanics
              <ArrowRight size={15} aria-hidden="true" />
            </Link>
            <Link to="/coach" className="btn-secondary">
              <Bot size={15} aria-hidden="true" />
              Ask AI Coach
            </Link>
          </div>
        </div>

        {/* Bottom-right pose tracking badge */}
        <div className="absolute bottom-4 right-4 z-10 hidden sm:flex items-center gap-2 rounded-full border border-line/80 bg-obsidian/80 px-3.5 py-1.5 font-mono text-[10.5px] uppercase tracking-[0.16em] text-muted backdrop-blur-sm">
          <span className="h-1.5 w-1.5 rounded-full bg-lime" aria-hidden="true" />
          Pose Tracking / 01
        </div>
      </section>

      {/* Primary KPI Strip — strictly real API values (never fabricated) */}
      <section aria-label="Performance metrics" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Performance Score"
          value={evo?.overall_performance_score !== null && evo?.overall_performance_score !== undefined ? evo.overall_performance_score.toFixed(1) : "—"}
          unit="/ 100"
          icon={Activity}
          accent="lime"
          footer={user ? `Twin v${evo?.digital_twin_version ?? 1} · ${evo?.confidence ?? "low"} confidence` : "Sign in to load Evolution score"}
        />
        <KpiCard
          label="Training Load"
          value={evo ? Math.round(evo.total_volume_kg).toLocaleString() : "—"}
          unit="kg"
          icon={Zap}
          accent="cyan"
          footer={user ? `${evo?.completed_sessions ?? 0} sessions (${range.toUpperCase()}) · ${evo?.streak_days ?? 0}d streak` : "Sign in to track volume"}
        />
        <KpiCard
          label="Landmark Visibility"
          value={movementQuality !== null ? movementQuality : "—"}
          unit="%"
          icon={Target}
          accent="lime"
          footer={last ? `Latest ${words(last.status)} assessment` : "No squat assessments saved"}
        />
        <KpiCard
          label="Recovery Index"
          value={readiness?.score_0_100 !== null && readiness?.score_0_100 !== undefined ? readiness.score_0_100 : "—"}
          unit="%"
          icon={HeartPulse}
          accent="cyan"
          footer={user ? (readiness?.label ?? "Log check-in to compute") : "Sign in for readiness"}
        />
      </section>

      {/* Quick Actions Bar */}
      <section aria-label="Quick actions" className="grid gap-3 sm:grid-cols-3">
        <Link to="/training" className="card-interactive flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-lime/25 bg-lime-soft text-lime">
              <Dumbbell size={18} aria-hidden="true" />
            </span>
            <div>
              <p className="font-display text-sm font-semibold text-ink">Start Workout</p>
              <p className="text-xs text-muted">Open Training Arena &amp; plans</p>
            </div>
          </div>
          <ArrowRight size={15} className="text-muted" aria-hidden="true" />
        </Link>
        <Link to="/video-analysis" className="card-interactive flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-cyan/25 bg-cyan-soft text-cyan">
              <Video size={18} aria-hidden="true" />
            </span>
            <div>
              <p className="font-display text-sm font-semibold text-ink">Upload Video</p>
              <p className="text-xs text-muted">Run pose &amp; movement analysis</p>
            </div>
          </div>
          <ArrowRight size={15} className="text-muted" aria-hidden="true" />
        </Link>
        <Link to="/lab/new" className="card-interactive flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-line bg-elevated text-ink">
              <Sparkles size={18} aria-hidden="true" />
            </span>
            <div>
              <p className="font-display text-sm font-semibold text-ink">Analyse a Squat</p>
              <p className="text-xs text-muted">Side-view joint-angle report</p>
            </div>
          </div>
          <ArrowRight size={15} className="text-muted" aria-hidden="true" />
        </Link>
      </section>

      {/* Latest Assessment + Measured Angles */}
      <section aria-labelledby="latest" className="card space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <Eyebrow dotColor="cyan">Biomechanics Snapshot</Eyebrow>
            <h2 id="latest">Latest assessment</h2>
          </div>
          {last && (
            <Link to={`/lab?id=${encodeURIComponent(last.assessment_id)}`} className="btn-secondary text-xs">
              Open latest report
            </Link>
          )}
        </div>

        {history.loading && <Loading>Loading assessments…</Loading>}
        {history.error && (
          <ErrorNote onRetry={history.reload}>
            Assessments could not be loaded ({history.error}). Check the backend.
          </ErrorNote>
        )}
        {history.data && !last && (
          <Empty icon={Activity} title="No saved assessments yet">
            Upload a side-view squat photo in <Link to="/lab/new" className="link">New Assessment</Link> to inspect measured joint angles here.
          </Empty>
        )}
        {last && (
          <>
            <p className="font-mono text-xs text-muted">
              {new Date(last.created_at).toLocaleString()} · <span className="capitalize text-ink">{words(last.status)}</span> · landmark visibility{" "}
              <span className="text-lime">{Math.round(last.confidence * 100)}%</span>
            </p>
            <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
              {Object.entries(last.angles).map(([k, v]) => (
                <div key={k} className="rounded-xl border border-line bg-obsidian/70 p-3.5">
                  <dt className="font-mono text-[11px] uppercase tracking-wider text-muted">{words(k)}</dt>
                  <dd className="mt-1.5 font-mono text-2xl font-medium text-ink tabular-nums">
                    {v === null ? <span className="text-sm text-muted">Not visible</span> : `${v.toFixed(0)}°`}
                  </dd>
                </div>
              ))}
            </dl>
          </>
        )}
      </section>

      {/* Main Lower Grid */}
      <div className="grid items-start gap-5 lg:grid-cols-[1.65fr_1fr]">
        <div className="space-y-5">
          {/* Recent Activity */}
          <section className="card space-y-3" aria-labelledby="recent">
            <div className="flex items-center justify-between gap-2">
              <h2 id="recent">Recent activity</h2>
              {all.length > 0 && (
                <Link to="/lab/history" className="font-mono text-xs text-lime hover:underline">
                  View all →
                </Link>
              )}
            </div>
            {history.loading && <Loading>Waiting for history…</Loading>}
            {history.data && all.length === 0 && <p className="py-4 text-sm text-muted">Nothing to list yet.</p>}
            <ul className="divide-y divide-line/80">
              {all.slice(0, 5).map((a) => (
                <li key={a.assessment_id}>
                  <Link
                    to={`/lab?id=${encodeURIComponent(a.assessment_id)}`}
                    className="flex items-center justify-between gap-3 rounded-lg px-2 py-3 text-sm transition-colors hover:bg-elevated"
                  >
                    <span className="font-mono text-xs text-ink">{new Date(a.created_at).toLocaleString()}</span>
                    <Badge tone={a.status === "assessed" || a.status === "completed" ? "lime" : "neutral"}>
                      {words(a.status)}
                    </Badge>
                  </Link>
                </li>
              ))}
            </ul>
          </section>

          {/* Active Goals & Highlights (when authenticated) */}
          {user && (
            <section className="card space-y-3" aria-labelledby="goals-preview">
              <div className="flex items-center justify-between gap-2">
                <h2 id="goals-preview">Active goals</h2>
                <Link to="/athlete/goals" className="font-mono text-xs text-lime hover:underline">
                  Manage goals →
                </Link>
              </div>
              {goals.length === 0 ? (
                <p className="text-sm text-muted">No goals configured yet. Set measurable targets to track longitudinal progress.</p>
              ) : (
                <div className="space-y-3">
                  {goals.slice(0, 3).map((g) => (
                    <div key={g.goal_id} className="rounded-xl border border-line bg-obsidian/50 p-3.5 space-y-2">
                      <div className="flex items-center justify-between gap-2 text-sm">
                        <span className="font-medium text-ink">{g.title}</span>
                        <span className="font-mono text-xs text-lime tabular-nums">
                          {g.current_value} / {g.target_value} {g.unit}
                        </span>
                      </div>
                      <ProgressBar value={g.progress_percentage} label={g.title} />
                    </div>
                  ))}
                </div>
              )}
              {evo?.highlights && evo.highlights.length > 0 && (
                <div className="border-t border-line/70 pt-3">
                  <p className="mb-2 flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-wider text-cyan">
                    <TrendingUp size={13} aria-hidden="true" />
                    Highlights
                  </p>
                  <ul className="space-y-1 text-xs text-slate-300">
                    {evo.highlights.slice(0, 3).map((h, i) => (
                      <li key={i}>• {h}</li>
                    ))}
                  </ul>
                </div>
              )}
            </section>
          )}
        </div>

        {/* Right Telemetry Column */}
        <div className="space-y-5">
          <section className="card space-y-3" aria-labelledby="sports">
            <h2 id="sports">Sports analysis</h2>
            {sports.error ? (
              <ErrorNote onRetry={sports.reload}>Could not load sports.</ErrorNote>
            ) : !sports.data ? (
              <Loading>Loading sports…</Loading>
            ) : (
              <ul className="divide-y divide-line/60 text-sm">
                {sports.data.map((s) => (
                  <li key={s.slug} className="flex items-center justify-between gap-3 py-2.5">
                    <span className="text-ink">{s.name}</span>
                    <Badge tone={s.analysis_available ? "lime" : "neutral"}>
                      {s.analysis_available ? "Squat ready" : "Coming soon"}
                    </Badge>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="card space-y-3" aria-labelledby="status">
            <h2 id="status">System status</h2>
            {health.error ? (
              <ErrorNote onRetry={health.reload}>Backend unreachable.</ErrorNote>
            ) : !health.data ? (
              <Loading>Checking…</Loading>
            ) : (
              <ul className="divide-y divide-line/60 text-sm">
                {health.data.overall && (
                  <li className="flex items-center justify-between gap-3 py-2.5 font-medium">
                    <span className="text-ink">Overall</span>
                    <Badge tone={health.data.overall === "healthy" ? "lime" : "warn"}>
                      {health.data.overall}
                    </Badge>
                  </li>
                )}
                {Object.entries(health.data.services).map(([k, v]) => (
                  <li key={k} className="flex items-center justify-between gap-3 py-2.5">
                    <span className="text-muted">{services[k] ?? k}</span>
                    <span className={`font-mono text-xs ${v ? "text-lime" : "text-warn"}`}>
                      {v ? "Connected" : "Unavailable"}
                    </span>
                  </li>
                ))}
                {health.data.dependencies?.ollama && (
                  <li className="flex items-center justify-between gap-3 py-2.5">
                    <span className="text-muted">Embeddings (Ollama)</span>
                    <span className={`font-mono text-xs ${health.data.dependencies.ollama.embedding_model_ready ? "text-lime" : "text-warn"}`}>
                      {health.data.dependencies.ollama.status === "healthy" ? "Ready" : health.data.dependencies.ollama.status}
                    </span>
                  </li>
                )}
                {health.data.knowledge_base && (
                  <li className="flex items-center justify-between gap-3 py-2.5">
                    <span className="text-muted">Ingestion worker</span>
                    <span className={`font-mono text-xs ${health.data.knowledge_base.worker_status === "healthy" ? "text-lime" : "text-warn"}`}>
                      {health.data.knowledge_base.worker_status}
                    </span>
                  </li>
                )}
              </ul>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
