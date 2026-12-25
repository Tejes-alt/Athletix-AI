import { useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../services/useApi";
import { BarList, TimeColumns, TrendLines } from "../components/charts";
import { Empty, ErrorNote, Loading, PageHeader, Tabs } from "../components/ui";

type Count = { _id: string; requests: number };
type Totals = { requests: number; successful: number; failed: number; fallbacks: number; retries?: number; input_tokens: number | null; output_tokens: number | null; average_ms: number | null; min_ms?: number | null; max_ms?: number | null; success_rate?: number | null; missing_token_data: number };
type Summary = { totals: Totals[]; by_provider: Count[]; by_model: Count[]; failures: Count[]; by_day?: Count[] };
type Row = { provider: string; model: string; status: string; category?: string; retry_count?: number; duration_ms: number; created_at: string };
type Provider = { provider: string; status: string; model: string | null };
type Group = { _id: string; count: number };
type Trend = { technique: string; points: { created_at: string; confidence: number; angles: Record<string, number | null> }[]; excluded: { not_assessed: number; low_confidence: number; no_measurements: number } };
type Assessments = { total: number; by_sport: Group[]; by_technique: Group[]; by_status: Group[]; by_day: Group[]; trends: Trend[]; trend_truncated: boolean };

const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
const nice = (s: string) => { const t = s.replace(/_/g, " "); return t.charAt(0).toUpperCase() + t.slice(1); };
const bars = (rows: { _id: string; requests?: number; count?: number }[], label = nice) => rows.map((r) => ({ label: label(r._id), value: r.count ?? r.requests ?? 0 }));
const STATUSES = ["ok", "authentication", "rate_limit", "model_not_found", "timeout", "invalid_response", "unavailable"];

const Cards = ({ items }: { items: (readonly [string, string | number])[] }) =>
  <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">{items.map(([k, v]) => <div key={k} className="card"><dt className="text-sm text-muted">{k}</dt><dd className="font-display text-3xl tabular-nums">{v}</dd></div>)}</dl>;

function AssessmentReport({ query }: { query: string }) {
  const { data, error, loading, reload } = useApi<Assessments>(`/api/v1/usage/assessments?${query}`);
  const [technique, setTechnique] = useState("");
  if (error) return <ErrorNote onRetry={reload}>Assessment analytics unavailable: {error}</ErrorNote>;
  if (!data) return <Loading>Loading assessment analytics…</Loading>;
  if (!data.total) return <Empty>{loading ? "Updating…" : <>No saved assessments in this period. <Link className="link" to="/lab/new">Analyse a squat</Link></>}</Empty>;
  const trend = data.trends.find((t) => t.technique === technique) ?? data.trends[0];
  const left = trend ? Object.values(trend.excluded).reduce((a, b) => a + b, 0) : 0;
  const times = trend?.points.map((p) => p.created_at) ?? [];
  const joint = (name: string) => [["Left", `left_${name}`], ["Right", `right_${name}`]].map(([n, k]) => ({ name: `${n} ${name}`, values: trend?.points.map((p) => p.angles[k]) ?? [] }));
  return (
    <div className="space-y-5" aria-busy={loading}>
      <Cards items={[["Saved assessments", data.total], ["Sports", data.by_sport.length], ["Techniques", data.by_technique.length], ["Active days", data.by_day.length]]} />
      <TimeColumns title="Assessment activity" unit="Assessments" rows={data.by_day.map((d) => ({ day: d._id, value: d.count }))} />
      <div className="grid gap-4 xl:grid-cols-3">
        <BarList title="Sport distribution" description="Saved assessments by sport." unit="Assessments" rows={bars(data.by_sport)} />
        <BarList title="Technique distribution" description="Saved assessments by technique." unit="Assessments" rows={bars(data.by_technique)} />
        <BarList title="Result status" description="What the analyser could conclude." unit="Assessments" rows={bars(data.by_status)} />
      </div>
      <section aria-labelledby="trends" className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3"><h2 id="trends">Assessment trends</h2>
          {data.trends.length > 1 && <label className="flex items-center gap-2">Technique<select value={trend?.technique} onChange={(e) => setTechnique(e.target.value)}>{data.trends.map((t) => <option key={t.technique} value={t.technique}>{nice(t.technique)}</option>)}</select></label>}</div>
        <p className="rounded-md border-l-2 border-amber-400 bg-panel px-4 py-2 text-sm text-slate-300">These charts show what was measured in each photo, not athlete progress. Camera position, frame timing and landmark visibility change 2D angles, and different techniques are never joined. Assessments are removed after the retention period (90 days by default).</p>
        {trend && left > 0 && <p className="text-sm text-muted">{left} {nice(trend.technique).toLowerCase()} assessment{left > 1 ? "s are" : " is"} left out of the trend: {([[trend.excluded.not_assessed, "not assessed as a squat"], [trend.excluded.low_confidence, "with landmark visibility below 50% or unknown"], [trend.excluded.no_measurements, "without knee or hip angles"]] as const).filter(([n]) => n > 0).map(([n, why]) => `${n} ${why}`).join(", ")}.</p>}
        {data.trend_truncated && <p className="text-sm text-muted">Only the newest 200 assessments are plotted.</p>}
        <div className="grid gap-4 lg:grid-cols-2">
          <TrendLines title="Knee angle by assessment" description="Degrees measured at the knee. A straighter joint is closer to 180°." unit="degrees" times={times} series={joint("knee")} />
          <TrendLines title="Hip angle by assessment" description="Degrees measured at the hip." unit="degrees" times={times} series={joint("hip")} />
        </div>
        <TrendLines title="Landmark visibility by assessment" description="Average visibility of the tracked joints. It reflects the photo, not the athlete." unit="%" domain={[0, 100]} times={times}
          series={[{ name: "Visibility", values: trend?.points.map((p) => p.confidence * 100) ?? [] }]} />
      </section>
    </div>
  );
}

function ProviderStatus() {
  const { data, error, reload } = useApi<Provider[]>("/api/v1/coach/providers");
  return (
    <section className="card" aria-labelledby="providers"><h2 id="providers" className="text-xl">Provider status now</h2>
      {error ? <ErrorNote onRetry={reload}>Provider status unavailable.</ErrorNote> : !data ? <Loading>Checking providers…</Loading> : data.length === 0 ? <p>No providers listed.</p>
        : <ul className="mt-2 divide-y divide-line">{data.map((p) => <li key={p.provider} className="py-2">{p.provider} ({p.model ?? "no model"}): <span className={p.status === "available" ? "text-good" : "text-amber-200"}>{p.status.replace(/_/g, " ")}</span></li>)}</ul>}
    </section>
  );
}

function AiReport({ dates, range }: { dates: URLSearchParams; range: string }) {
  const [provider, setProvider] = useState("");
  const [model, setModel] = useState("");
  const [status, setStatus] = useState("");
  const [paged, setPaged] = useState({ key: "", page: 0 });
  const q = new URLSearchParams(dates);
  if (provider) q.set("provider", provider);
  if (model) q.set("model", model);
  if (status) q.set("status", status);
  const key = `${q}|${range}`, page = paged.key === key ? paged.page : 0; // any filter change returns to page 1
  const setPage = (n: number) => setPaged({ key, page: n });
  const all = useApi<Summary>(`/api/v1/usage/summary?${dates}`); // model choices for the period
  const summary = useApi<Summary>(`/api/v1/usage/summary?${q}`);
  const history = useApi<{ items: Row[]; total: number }>(`/api/v1/usage?${q}&limit=20&skip=${page * 20}`);
  const models = [...new Set([...(all.data?.by_model.map((m) => m._id).filter((m) => m !== "unknown") ?? []), ...(model ? [model] : [])])];
  const pick = (label: string, value: string, set: (v: string) => void, anyText: string, options: string[]) =>
    <select aria-label={label} className="max-w-full" value={value} onChange={(e) => set(e.target.value)}><option value="">{anyText}</option>{options.map((o) => <option key={o} value={o}>{o.replace(/_/g, " ")}</option>)}</select>;
  const filters = <div className="flex flex-wrap gap-3">
    {pick("Provider", provider, setProvider, "All providers", ["gemini", "groq", "ollama"])}
    {pick("Model", model, setModel, "All models", models)}
    {pick("Status", status, setStatus, "All statuses", STATUSES)}
  </div>;
  const failed = summary.error ?? history.error;
  let body;
  if (failed) body = <ErrorNote onRetry={() => { summary.reload(); history.reload(); }}>Usage data unavailable: {failed}</ErrorNote>;
  else if (!summary.data || !history.data) body = <Loading>Loading…</Loading>;
  else {
    const t = summary.data.totals[0];
    body = !t || t.requests === 0 ? <Empty>No AI requests recorded for these filters.</Empty> : (
      <div className="space-y-5" aria-busy={summary.loading || history.loading}>
        <Cards items={[["Requests", t.requests], ["Successful", t.successful], ["Failed", t.failed], ["Fallbacks", t.fallbacks],
          ["Input tokens", t.input_tokens ?? "Not reported"], ["Output tokens", t.output_tokens ?? "Not reported"], ["Success rate", t.success_rate == null ? "Not reported" : `${(t.success_rate * 100).toFixed(1)}%`], ["Average time (ms)", t.average_ms == null ? "Not reported" : Math.round(t.average_ms)], ["Min / Max (ms)", t.min_ms == null || t.max_ms == null ? "Not reported" : `${Math.round(t.min_ms)} / ${Math.round(t.max_ms)}`]]} />
        {t.missing_token_data > 0 && <p className="text-sm text-muted">{t.missing_token_data} requests lack full token data, so token totals are partial.</p>}
        <TimeColumns title="AI requests over time" unit="Requests" rows={(summary.data.by_day ?? []).map((d) => ({ day: d._id, value: d.requests }))} />
        <div className="grid gap-4 xl:grid-cols-3">
          <BarList title="Providers" description="Requests by provider." unit="Requests" rows={bars(summary.data.by_provider, (s) => s)} />
          <BarList title="Models" description="Requests by model." unit="Requests" rows={bars(summary.data.by_model, (s) => s)} />
          <BarList title="Failures" description="Failed requests by reason." unit="Requests" rows={bars(summary.data.failures)} empty="No failures." />
        </div>
        <section className="card"><h2 className="text-xl">Request log</h2>
          <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Request log"><table className="w-full tabular-nums"><thead><tr>{["Time", "Category", "Provider", "Model", "Status", "Retries", "Time (ms)"].map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
            <tbody>{history.data.items.map((r, i) => <tr key={i}><td>{new Date(r.created_at).toLocaleString()}</td><td>{r.category ?? "—"}</td><td>{r.provider}</td><td>{r.model}</td><td>{r.status.replace(/_/g, " ")}</td><td>{r.retry_count ?? 0}</td><td>{r.duration_ms}</td></tr>)}</tbody></table></div>
          <nav aria-label="Request log pages" className="mt-3 flex items-center gap-4"><button className="btn-secondary" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button><span role="status">Page {page + 1}</span>
            <button className="btn-secondary" disabled={(page + 1) * 20 >= history.data.total} onClick={() => setPage(page + 1)}>Next</button></nav>
        </section>
      </div>);
  }
  return <><ProviderStatus />{filters}{body}</>;
}

export function Usage() {
  const [tab, setTab] = useState<"assessments" | "ai">("assessments");
  const [dates, setDates] = useState({ start: "", end: "" });
  const q = new URLSearchParams({ tz });
  if (dates.start) q.set("start", new Date(`${dates.start}T00:00`).toISOString());
  if (dates.end) {
    const next = new Date(`${dates.end}T00:00`);
    next.setDate(next.getDate() + 1); // local calendar day, safe across clock changes
    q.set("end", next.toISOString());
  }
  const format = (x: Date) => x.toLocaleDateString("en-CA");
  const preset = (days: number) => {
    if (!days) return { start: "", end: "" };
    const d = new Date(); d.setDate(d.getDate() - days + 1);
    return { start: format(d), end: format(new Date()) };
  };
  const badRange = !!dates.start && !!dates.end && dates.start > dates.end;
  return (
    <div className="space-y-5">
      <PageHeader title="Usage Analytics">Your saved assessments and AI requests. Days are shown in your time zone ({tz}).</PageHeader>
      <fieldset className="flex flex-wrap items-end gap-3"><legend className="sr-only">Date filter</legend>
        {([[7, "Last 7 days"], [30, "Last 30 days"], [0, "All time"]] as const).map(([n, label]) => {
          const on = preset(n).start === dates.start && preset(n).end === dates.end;
          return <button key={n} type="button" aria-pressed={on} className={`btn-secondary ${on ? "border-cyan bg-raised text-cyan" : ""}`} onClick={() => setDates(preset(n))}>{label}</button>;
        })}
        <label className="flex items-center gap-2 text-sm">From<input aria-label="From date" type="date" value={dates.start} onChange={(e) => setDates({ ...dates, start: e.target.value })} /></label>
        <label className="flex items-center gap-2 text-sm">To<input aria-label="To date" type="date" value={dates.end} onChange={(e) => setDates({ ...dates, end: e.target.value })} /></label>
      </fieldset>
      <Tabs label="Analytics views" tabs={[["assessments", "Assessments"], ["ai", "AI requests"]] as const} value={tab} onChange={setTab}>
        {badRange ? <ErrorNote>The From date must be on or before the To date.</ErrorNote>
          : tab === "assessments" ? <AssessmentReport query={q.toString()} /> : <AiReport dates={q} range={`${dates.start}${dates.end}`} />}
      </Tabs>
    </div>
  );
}
