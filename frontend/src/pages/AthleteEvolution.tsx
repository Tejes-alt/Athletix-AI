import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  Award,
  Box,
  ChevronRight,
  FileText,
  Flame,
  HeartPulse,
  Sparkles,
  Target,
  TrendingUp,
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
} from "../components/ui";

const RANGES = ["7d", "30d", "90d", "6m", "1y", "all"] as const;

type Overview = {
  range: string;
  overall_performance_score: number | null;
  confidence: string;
  completed_sessions: number;
  total_volume_kg: number;
  streak_days: number;
  digital_twin_version: number;
  milestones: { milestone_key: string; title: string; description: string; achieved_at: string }[];
  highlights: string[];
  attention: string[];
};

type TrendPoint = { week: string; volume_kg: number; sessions: number; duration_minutes: number };
type AIInsight = {
  summary: string;
  positive_developments: string[];
  areas_requiring_attention: string[];
  recommendations: string[];
  generation_mode: string;
  limitations: string[];
};

export function AthleteEvolution() {
  const { authFetch, user } = useAuth();
  const [range, setRange] = useState<string>("30d");
  const [overview, setOverview] = useState<Overview | null>(null);
  const [trends, setTrends] = useState<TrendPoint[]>([]);
  const [insight, setInsight] = useState<AIInsight | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyInsight, setBusyInsight] = useState(false);
  const [error, setError] = useState("");

  const load = async (rKey = range) => {
    setLoading(true);
    setError("");
    try {
      const [oR, tR] = await Promise.all([
        authFetch(`/api/v1/evolution/overview?range=${rKey}`),
        authFetch(`/api/v1/evolution/trends?range=${rKey}`),
      ]);
      if (!oR.ok || !tR.ok) throw new Error("Could not load Athlete Evolution data.");
      setOverview(await oR.json());
      setTrends((await tR.json()).points || []);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Error loading evolution");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (user) load(range);
    else setLoading(false);
  }, [user, range]);

  const runInsight = async () => {
    setBusyInsight(true);
    setError("");
    try {
      const r = await authFetch("/api/v1/evolution/insights/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ focus: "weekly_review" }),
      });
      if (!r.ok) throw new Error(`Could not generate insight (HTTP ${r.status})`);
      setInsight(await r.json());
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "AI insight failed");
    } finally {
      setBusyInsight(false);
    }
  };

  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Longitudinal Analysis" title="Athlete Evolution">
          Track performance changes and explore your development with the Digital Twin.
        </PageHeader>
        <AuthGate
          title="Sign in to view Athlete Evolution"
          description="Longitudinal trends, Digital Twin versioning, baselines, and AI insights are generated strictly from your saved training data."
        />
      </div>
    );
  }

  if (loading) return <Loading>Loading Athlete Evolution…</Loading>;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Longitudinal Analysis"
        title="Athlete Evolution"
        actions={
          <button type="button" disabled={busyInsight} onClick={runInsight} className="btn-primary">
            <Sparkles size={15} aria-hidden="true" />
            {busyInsight ? "Analyzing…" : "Generate AI Insight"}
          </button>
        }
      >
        Track performance changes and explore your development with the Digital Twin.
      </PageHeader>

      {error && <ErrorNote onRetry={() => load(range)}>{error}</ErrorNote>}

      {/* KPI Row matching approved Figma */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Performance Score"
          value={
            overview?.overall_performance_score !== null && overview?.overall_performance_score !== undefined
              ? overview.overall_performance_score.toFixed(1)
              : "—"
          }
          unit="/ 100"
          icon={Activity}
          accent="lime"
          footer={`Confidence: ${overview?.confidence ?? "low"} · Twin v${overview?.digital_twin_version ?? 1}`}
        />
        <KpiCard
          label={`Training Load (${range.toUpperCase()})`}
          value={Math.round(overview?.total_volume_kg ?? 0).toLocaleString()}
          unit="kg"
          icon={Zap}
          accent="cyan"
          footer={`${overview?.completed_sessions ?? 0} completed sessions`}
        />
        <KpiCard
          label="Completed Sessions"
          value={overview?.completed_sessions ?? 0}
          icon={Target}
          accent="lime"
          footer={`Window: ${range.toUpperCase()}`}
        />
        <KpiCard
          label="Current Streak"
          value={overview?.streak_days ?? 0}
          unit="days"
          icon={Flame}
          accent="cyan"
          footer="Consecutive active days"
        />
      </div>

      {/* Performance Trends Chart Card matching approved Figma */}
      <section className="card space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <h2 className="font-display text-xl font-semibold text-ink">Performance Trends</h2>
            <p className="text-xs text-muted">How your training volume and session count change over time</p>
          </div>
          {/* Segmented Time Range Control */}
          <div
            className="inline-flex flex-wrap items-center gap-0.5 rounded-xl border border-line bg-obsidian p-1"
            role="group"
            aria-label="Trend time range"
          >
            {RANGES.map((r) => (
              <button
                key={r}
                type="button"
                aria-pressed={range === r}
                onClick={() => setRange(r)}
                className={`min-h-[2rem] rounded-lg px-3 font-mono text-[11px] uppercase transition-colors ${
                  range === r ? "bg-elevated text-ink font-semibold border border-line" : "text-muted hover:text-ink"
                }`}
              >
                {r}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap gap-4 text-xs text-muted">
          <span className="inline-flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-lime" aria-hidden="true" />
            Weekly Volume (kg)
          </span>
          <span className="inline-flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-cyan" aria-hidden="true" />
            Duration (min)
          </span>
        </div>

        {trends.length === 0 ? (
          <Empty icon={TrendingUp} title="No trend points yet">
            Complete workouts in the <Link to="/training" className="link">Training Arena</Link> to populate real longitudinal curves.
          </Empty>
        ) : (
          <div className="h-[300px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trends} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="obsLimeArea" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#C6F36A" stopOpacity={0.22} />
                    <stop offset="100%" stopColor="#C6F36A" stopOpacity={0.0} />
                  </linearGradient>
                  <linearGradient id="obsCyanArea" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#56D6E8" stopOpacity={0.14} />
                    <stop offset="100%" stopColor="#56D6E8" stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#28313D" strokeDasharray="3 4" vertical={false} />
                <XAxis
                  dataKey="week"
                  tick={{ fill: "#8793A3", fontSize: 11, fontFamily: "IBM Plex Mono, monospace" }}
                  axisLine={{ stroke: "#28313D" }}
                  tickLine={false}
                />
                <YAxis
                  yAxisId="vol"
                  tick={{ fill: "#8793A3", fontSize: 11, fontFamily: "IBM Plex Mono, monospace" }}
                  axisLine={false}
                  tickLine={false}
                  width={52}
                />
                <YAxis
                  yAxisId="dur"
                  orientation="right"
                  tick={{ fill: "#56D6E8", fontSize: 11, fontFamily: "IBM Plex Mono, monospace" }}
                  axisLine={false}
                  tickLine={false}
                  width={44}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#10141B",
                    borderColor: "#28313D",
                    borderRadius: "10px",
                    fontSize: "12px",
                    fontFamily: "IBM Plex Mono, monospace",
                    color: "#F1F4F7",
                  }}
                />
                <Area
                  yAxisId="vol"
                  type="monotone"
                  dataKey="volume_kg"
                  name="Volume (kg)"
                  stroke="#C6F36A"
                  strokeWidth={2.2}
                  fill="url(#obsLimeArea)"
                  isAnimationActive={false}
                  dot={{ r: 3.5, fill: "#090B0F", stroke: "#C6F36A", strokeWidth: 2 }}
                  activeDot={{ r: 5.5, fill: "#C6F36A", stroke: "#090B0F", strokeWidth: 2 }}
                />
                <Area
                  yAxisId="dur"
                  type="monotone"
                  dataKey="duration_minutes"
                  name="Duration (min)"
                  stroke="#56D6E8"
                  strokeWidth={2}
                  fill="url(#obsCyanArea)"
                  isAnimationActive={false}
                  dot={{ r: 3, fill: "#090B0F", stroke: "#56D6E8", strokeWidth: 2 }}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      {/* AI Insight Panel */}
      {insight && (
        <section className="card border-lime/30 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 font-display text-lg font-semibold text-lime">
              <Sparkles size={16} aria-hidden="true" />
              Grounded AI Performance Insight
            </h2>
            <Badge tone="cyan">mode: {insight.generation_mode}</Badge>
          </div>
          <p className="text-sm leading-relaxed text-ink">{insight.summary}</p>
          <div className="grid gap-4 md:grid-cols-2 text-sm">
            <div className="rounded-xl border border-line bg-obsidian/50 p-3.5">
              <p className="mb-1.5 font-mono text-[11px] uppercase tracking-wider text-lime">Positive Developments</p>
              <ul className="space-y-1 text-slate-300">
                {insight.positive_developments.map((x, i) => (
                  <li key={i}>• {x}</li>
                ))}
              </ul>
            </div>
            <div className="rounded-xl border border-line bg-obsidian/50 p-3.5">
              <p className="mb-1.5 font-mono text-[11px] uppercase tracking-wider text-warn">Areas Requiring Attention</p>
              <ul className="space-y-1 text-slate-300">
                {insight.areas_requiring_attention.map((x, i) => (
                  <li key={i}>• {x}</li>
                ))}
              </ul>
            </div>
          </div>
          {insight.limitations?.length > 0 && (
            <p className="text-xs text-muted">Limitations: {insight.limitations.join(" · ")}</p>
          )}
        </section>
      )}

      {/* Related Evolution Modules */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {[
          { to: "/athlete/twin", icon: Box, title: "Digital Twin", desc: "Versioned snapshots & provenance", tone: "text-lime" },
          { to: "/athlete/intelligence", icon: TrendingUp, title: "Performance Intelligence", desc: "Strengths, plateaus & regressions", tone: "text-cyan" },
          { to: "/athlete/forecasts", icon: Sparkles, title: "Forecasts", desc: "Projections & 95% confidence bands", tone: "text-lime" },
          { to: "/athlete/goals", icon: Target, title: "Goals", desc: "Targets & milestone tracking", tone: "text-cyan" },
          { to: "/athlete/recovery", icon: HeartPulse, title: "Recovery & Readiness", desc: "Self-reported check-ins & context", tone: "text-lime" },
          { to: "/athlete/reports", icon: FileText, title: "Reports", desc: "PDF & JSON development reports", tone: "text-cyan" },
        ].map((m) => (
          <Link key={m.to} to={m.to} className="card-interactive flex items-center justify-between gap-3">
            <div className="flex items-start gap-3">
              <m.icon size={18} className={`${m.tone} mt-0.5 shrink-0`} aria-hidden="true" />
              <div>
                <p className="font-display text-sm font-semibold text-ink">{m.title}</p>
                <p className="text-xs text-muted">{m.desc}</p>
              </div>
            </div>
            <ChevronRight size={15} className="text-muted shrink-0" aria-hidden="true" />
          </Link>
        ))}
      </div>

      {/* Milestones */}
      <section className="card space-y-3">
        <h2 className="flex items-center gap-2 font-display text-lg font-semibold">
          <Award size={17} className="text-lime" aria-hidden="true" />
          Milestones
        </h2>
        {!overview?.milestones?.length ? (
          <Empty>No milestones earned yet. Complete your first session to unlock your first badge.</Empty>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {overview.milestones.map((m) => (
              <div key={m.milestone_key} className="rounded-xl border border-line bg-obsidian/60 p-4 text-sm">
                <p className="font-display font-semibold text-lime">{m.title}</p>
                <p className="mt-1 text-xs text-muted">{m.description}</p>
                <p className="mt-2 font-mono text-[10px] text-muted">{m.achieved_at?.slice(0, 10)}</p>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
