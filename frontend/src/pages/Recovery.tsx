import { useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { HeartPulse, Info } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { AuthGate, Empty, ErrorNote, KpiCard, Loading, PageHeader } from "../components/ui";

type Readiness = {
  status: string;
  score_0_100: number | null;
  label: string;
  contributing_inputs: string[];
  missing_inputs: string[];
  data_freshness: string;
  note: string;
};
type RecObs = {
  observation_id: string;
  observed_at: string;
  sleep_duration_hours?: number;
  perceived_recovery?: number;
  fatigue?: number;
  soreness?: number;
  readiness_score?: number;
};

export function Recovery() {
  const { authFetch, user } = useAuth();
  const [readiness, setReadiness] = useState<Readiness | null>(null);
  const [history, setHistory] = useState<RecObs[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");
  const [form, setForm] = useState({
    sleep_duration_hours: 7.5,
    perceived_recovery: 4,
    fatigue: 2,
    soreness: 2,
    readiness_score: 4,
  });

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const [rR, hR] = await Promise.all([
        authFetch("/api/v1/recovery/readiness"),
        authFetch("/api/v1/recovery/history"),
      ]);
      if (rR.ok) setReadiness(await rR.json());
      if (hR.ok) setHistory((await hR.json()).items || []);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load recovery");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (user) load();
    else setLoading(false);
  }, [user]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg("");
    setError("");
    const r = await authFetch("/api/v1/recovery/observations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(form),
    });
    if (r.ok) {
      setMsg("Recovery check-in saved and Digital Twin updated.");
      load();
    } else setError(`Could not save check-in (HTTP ${r.status})`);
  };

  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Readiness Context" title="Recovery & Readiness">
          Self-reported check-ins feeding your transparent readiness index (not medical measurements).
        </PageHeader>
        <AuthGate
          title="Sign in to track Recovery & Readiness"
          description="Log sleep duration, perceived recovery, fatigue, and soreness to contextualize your training load."
        />
      </div>
    );
  }
  if (loading) return <Loading>Loading recovery &amp; readiness…</Loading>;

  const chartData = [...history]
    .reverse()
    .map((h) => ({
      date: h.observed_at.slice(5, 10),
      sleep: h.sleep_duration_hours ?? null,
      recovery: h.perceived_recovery ?? null,
      fatigue: h.fatigue ?? null,
    }));

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Readiness Context" title="Recovery & Readiness">
        Optional self-reported check-ins (not medical measurements) feeding your transparent readiness index.
      </PageHeader>

      {error && <ErrorNote onRetry={load}>{error}</ErrorNote>}
      {msg && (
        <p role="status" className="rounded-card border border-lime/30 bg-lime-soft px-4 py-2.5 text-sm text-lime">
          {msg}
        </p>
      )}

      {/* Limitation Transparency Notice */}
      <div className="flex items-start gap-2.5 rounded-card border border-cyan/25 bg-cyan-soft/40 px-4 py-3 text-xs text-slate-200">
        <Info size={15} className="mt-0.5 shrink-0 text-cyan" aria-hidden="true" />
        <p>
          Data limitation: readiness scores are derived solely from self-reported athlete check-ins and training history. No wearable HRV or clinical biometric sensors are required or inferred.
        </p>
      </div>

      {readiness && (
        <div className="grid gap-4 sm:grid-cols-3">
          <KpiCard
            label="Readiness Score"
            value={readiness.score_0_100 !== null ? readiness.score_0_100 : "—"}
            unit="/ 100"
            icon={HeartPulse}
            accent="lime"
            footer={`${readiness.label} · ${readiness.data_freshness}`}
          />
          <div className="card space-y-1.5 text-sm">
            <p className="font-mono text-[10.5px] uppercase tracking-[0.14em] text-cyan">Contributing Inputs</p>
            <p className="text-ink">{readiness.contributing_inputs.join(", ") || "None recorded yet"}</p>
          </div>
          <div className="card space-y-1.5 text-sm">
            <p className="font-mono text-[10.5px] uppercase tracking-[0.14em] text-warn">Missing Inputs</p>
            <p className="text-slate-300">{readiness.missing_inputs.join(", ") || "All inputs present"}</p>
          </div>
        </div>
      )}

      {/* Check-In Form */}
      <form onSubmit={submit} className="card grid gap-3 sm:grid-cols-5 items-end text-xs">
        <label className="flex flex-col gap-1 font-mono uppercase tracking-wider text-muted">
          Sleep (hours)
          <input type="number" step="0.5" min={0} max={24} value={form.sleep_duration_hours} onChange={(e) => setForm({ ...form, sleep_duration_hours: Number(e.target.value) })} className="obs-input" />
        </label>
        <label className="flex flex-col gap-1 font-mono uppercase tracking-wider text-muted">
          Recovery (1–5)
          <input type="number" min={1} max={5} value={form.perceived_recovery} onChange={(e) => setForm({ ...form, perceived_recovery: Number(e.target.value) })} className="obs-input" />
        </label>
        <label className="flex flex-col gap-1 font-mono uppercase tracking-wider text-muted">
          Fatigue (1–5)
          <input type="number" min={1} max={5} value={form.fatigue} onChange={(e) => setForm({ ...form, fatigue: Number(e.target.value) })} className="obs-input" />
        </label>
        <label className="flex flex-col gap-1 font-mono uppercase tracking-wider text-muted">
          Soreness (1–5)
          <input type="number" min={1} max={5} value={form.soreness} onChange={(e) => setForm({ ...form, soreness: Number(e.target.value) })} className="obs-input" />
        </label>
        <button type="submit" className="btn-primary w-full">Log Check-In</button>
      </form>

      {/* Trend Chart */}
      {chartData.length > 0 && (
        <section className="card space-y-3">
          <h2 className="font-display text-lg font-semibold">Readiness Trends</h2>
          <div className="h-[240px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#28313D" strokeDasharray="3 4" vertical={false} />
                <XAxis dataKey="date" tick={{ fill: "#8793A3", fontSize: 11, fontFamily: "IBM Plex Mono, monospace" }} />
                <YAxis tick={{ fill: "#8793A3", fontSize: 11, fontFamily: "IBM Plex Mono, monospace" }} width={40} />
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
                <Area type="monotone" dataKey="sleep" name="Sleep (h)" stroke="#56D6E8" fill="#56D6E8" fillOpacity={0.12} strokeWidth={2} />
                <Area type="monotone" dataKey="recovery" name="Recovery (1-5)" stroke="#C6F36A" fill="#C6F36A" fillOpacity={0.12} strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </section>
      )}

      {/* History Table */}
      <section className="card space-y-3">
        <h2 className="font-display text-lg font-semibold">Recovery History</h2>
        {history.length === 0 ? (
          <Empty>No check-ins recorded yet.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="text-sm">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Sleep</th>
                  <th>Recovery</th>
                  <th>Fatigue</th>
                  <th>Soreness</th>
                </tr>
              </thead>
              <tbody>
                {history.map((h) => (
                  <tr key={h.observation_id}>
                    <td className="font-mono text-xs text-muted">{h.observed_at?.slice(0, 10)}</td>
                    <td className="font-mono">{h.sleep_duration_hours ?? "—"} h</td>
                    <td className="font-mono text-lime">{h.perceived_recovery ?? "—"}/5</td>
                    <td className="font-mono">{h.fatigue ?? "—"}/5</td>
                    <td className="font-mono">{h.soreness ?? "—"}/5</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
