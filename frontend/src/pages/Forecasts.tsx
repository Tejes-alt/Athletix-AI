import { useEffect, useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Sparkles } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { AuthGate, Badge, Empty, ErrorNote, Loading, PageHeader } from "../components/ui";

type Forecast = {
  forecast_id: string;
  status: string;
  metric_name: string;
  unit: string;
  horizon_weeks: number;
  method: string;
  observation_count: number;
  prediction: number | null;
  confidence_interval: { lower_95: number; upper_95: number } | null;
  projections: { week_ahead: number; predicted_value: number; lower_95: number; upper_95: number }[];
  limitations: string[];
};

export function Forecasts() {
  const { authFetch, user } = useAuth();
  const [items, setItems] = useState<Forecast[]>([]);
  const [metric, setMetric] = useState("weekly_volume_kg");
  const [horizon, setHorizon] = useState(4);
  const [method, setMethod] = useState("auto");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = () => {
    setLoading(true);
    authFetch("/api/v1/evolution/forecasts")
      .then((r) => r.json())
      .then((d) => setItems(d.items || []))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (user) load();
    else setLoading(false);
  }, [user]);

  const generate = async () => {
    setBusy(true);
    setError("");
    try {
      const r = await authFetch("/api/v1/evolution/forecasts/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ metric_name: metric, horizon_weeks: horizon, method }),
      });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      load();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Forecast failed");
    } finally {
      setBusy(false);
    }
  };

  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Statistical Projection" title="Performance Forecasts">
          Statistical projections with 95% confidence intervals. Insufficient history is reported explicitly.
        </PageHeader>
        <AuthGate title="Sign in to view forecasts" description="Statistical forecasts are generated from your historical training time series." />
      </div>
    );
  }
  if (loading) return <Loading>Loading forecasts…</Loading>;

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Statistical Projection" title="Performance Forecasts">
        Statistical projections with explicit 95% confidence intervals. Uncertainty is always reported — never fabricated certainty.
      </PageHeader>
      {error && <ErrorNote>{error}</ErrorNote>}

      <div className="card flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted">
          Metric
          <select value={metric} onChange={(e) => setMetric(e.target.value)}>
            <option value="weekly_volume_kg">Weekly Volume (kg)</option>
            <option value="weekly_sessions">Weekly Sessions</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted">
          Horizon
          <select value={horizon} onChange={(e) => setHorizon(Number(e.target.value))}>
            <option value={2}>2 weeks</option>
            <option value={4}>4 weeks</option>
            <option value={8}>8 weeks</option>
            <option value={12}>12 weeks</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted">
          Method
          <select value={method} onChange={(e) => setMethod(e.target.value)}>
            <option value="auto">Auto (Linear)</option>
            <option value="linear">Linear Regression</option>
            <option value="moving_average">Moving Average</option>
            <option value="exponential_smoothing">Exponential Smoothing</option>
          </select>
        </label>
        <button type="button" disabled={busy} onClick={generate} className="btn-primary">
          <Sparkles size={15} aria-hidden="true" />
          {busy ? "Computing…" : "Generate Forecast"}
        </button>
      </div>

      {items.length === 0 ? (
        <Empty>No forecasts generated yet. Choose a metric and horizon above to compute a statistical projection.</Empty>
      ) : (
        <div className="space-y-5">
          {items.map((fc) => (
            <article key={fc.forecast_id} className="card space-y-4 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="font-display text-lg font-semibold capitalize text-ink">
                    {fc.metric_name.replace(/_/g, " ")} ({fc.horizon_weeks}-week horizon)
                  </h2>
                  <p className="font-mono text-xs text-muted">
                    Method: {fc.method} · n = {fc.observation_count} observations
                  </p>
                </div>
                <Badge tone={fc.status === "ok" ? "lime" : "warn"}>{fc.status}</Badge>
              </div>

              {fc.projections?.length > 0 && (
                <div className="h-[220px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart
                      data={fc.projections.map((p) => ({
                        label: `W+${p.week_ahead}`,
                        predicted: p.predicted_value,
                        upper: p.upper_95,
                        lower: p.lower_95,
                      }))}
                      margin={{ top: 8, right: 12, left: 0, bottom: 0 }}
                    >
                      <CartesianGrid stroke="#28313D" strokeDasharray="3 4" vertical={false} />
                      <XAxis dataKey="label" tick={{ fill: "#8793A3", fontSize: 11, fontFamily: "IBM Plex Mono, monospace" }} />
                      <YAxis tick={{ fill: "#8793A3", fontSize: 11, fontFamily: "IBM Plex Mono, monospace" }} width={52} />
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
                      <Area type="monotone" dataKey="upper" name="Upper 95% CI" stroke="none" fill="#56D6E8" fillOpacity={0.12} />
                      <Area type="monotone" dataKey="lower" name="Lower 95% CI" stroke="none" fill="#090B0F" fillOpacity={1} />
                      <Line type="monotone" dataKey="predicted" name={`Predicted (${fc.unit})`} stroke="#C6F36A" strokeWidth={2.2} dot={{ r: 4, fill: "#090B0F", stroke: "#C6F36A", strokeWidth: 2 }} />
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              )}

              {fc.prediction !== null && fc.confidence_interval && (
                <p className="font-mono text-xs text-ink">
                  Endpoint estimate: <span className="text-lime">{fc.prediction.toFixed(1)} {fc.unit}</span> · 95% CI: [{fc.confidence_interval.lower_95.toFixed(1)}, {fc.confidence_interval.upper_95.toFixed(1)}]
                </p>
              )}

              {fc.limitations?.length > 0 && (
                <p className="rounded-lg border border-warn/25 bg-warn/5 px-3 py-2 text-xs text-amber-200">
                  {fc.limitations.join(" · ")}
                </p>
              )}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
