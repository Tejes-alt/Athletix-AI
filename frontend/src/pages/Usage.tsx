import { useState } from "react";
import { useApi } from "../services/useApi";

type Count = { _id: string; requests: number };
type Totals = { requests: number; successful: number; failed: number; fallbacks: number; input_tokens: number | null; output_tokens: number | null; average_ms: number | null; missing_token_data: number };
type Summary = { totals: Totals[]; by_provider: Count[]; by_model: Count[]; failures: Count[] };
type Row = { provider: string; model: string; status: string; duration_ms: number; created_at: string };
type Provider = { provider: string; status: string; model: string | null };
const field = "rounded-lg bg-panel p-2";

function Bars({ title, rows }: { title: string; rows: Count[] }) {
  const max = Math.max(1, ...rows.map((r) => r.requests));
  return (
    <section className="rounded-lg bg-panel p-4"><h2 className="font-bold">{title}</h2>
      {rows.length === 0 && <p>None recorded.</p>}
      {rows.map((r) => <div key={r._id} className="mt-2"><p>{r._id}: {r.requests}</p>
        <div className="h-2 rounded bg-cyan" style={{ width: `${(r.requests / max) * 100}%` }} /></div>)}
    </section>
  );
}

function Report({ query, page, setPage }: { query: string; page: number; setPage: (n: number) => void }) {
  const summary = useApi<Summary>(`/api/v1/usage/summary?${query}`);
  const history = useApi<{ items: Row[]; total: number }>(`/api/v1/usage?${query}&limit=20&skip=${page * 20}`);
  if (summary.error || history.error) return <p role="alert">Usage data unavailable: {summary.error ?? history.error}</p>;
  if (!summary.data || !history.data) return <p>Loading…</p>;
  const t = summary.data.totals[0];
  if (!t || t.requests === 0) return <p>No AI requests recorded for these filters.</p>;
  const cards = [["Requests", t.requests], ["Successful", t.successful], ["Failed", t.failed], ["Fallbacks", t.fallbacks],
    ["Input tokens", t.input_tokens ?? "Not reported"], ["Output tokens", t.output_tokens ?? "Not reported"],
    ["Average ms", t.average_ms == null ? "n/a" : Math.round(t.average_ms)]];
  return (
    <>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">{cards.map(([k, v]) => <div key={k} className="rounded-lg bg-panel p-4"><p>{k}</p><p className="text-2xl font-bold">{v}</p></div>)}</div>
      {t.missing_token_data > 0 && <p>{t.missing_token_data} requests lack full token data, so token totals are partial.</p>}
      <div className="grid gap-3 md:grid-cols-3"><Bars title="Providers" rows={summary.data.by_provider} /><Bars title="Models" rows={summary.data.by_model} /><Bars title="Failures" rows={summary.data.failures} /></div>
      <div className="overflow-x-auto"><table className="w-full text-left"><thead><tr><th>Time</th><th>Provider</th><th>Model</th><th>Status</th><th>ms</th></tr></thead>
        <tbody>{history.data.items.map((r, i) => <tr key={i}><td>{new Date(r.created_at).toLocaleString()}</td><td>{r.provider}</td><td>{r.model}</td><td>{r.status}</td><td>{r.duration_ms}</td></tr>)}</tbody></table></div>
      <div className="flex gap-4"><button disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button><span>Page {page + 1}</span>
        <button disabled={(page + 1) * 20 >= history.data.total} onClick={() => setPage(page + 1)}>Next</button></div>
    </>
  );
}

export function Usage() {
  const [f, setF] = useState({ provider: "", start: "", end: "" });
  const [page, setPage] = useState(0);
  const providers = useApi<Provider[]>("/api/v1/coach/providers");
  const set = (k: string, v: string) => { setF({ ...f, [k]: v }); setPage(0); };
  const q = new URLSearchParams();
  if (f.provider) q.set("provider", f.provider);
  if (f.start) q.set("start", new Date(`${f.start}T00:00`).toISOString());
  if (f.end) {
    const next = new Date(`${f.end}T00:00`);
    next.setDate(next.getDate() + 1); // local calendar day, safe across clock changes
    q.set("end", next.toISOString());
  }
  const badRange = !!f.start && !!f.end && f.start > f.end;
  return (
    <div className="space-y-5">
      <h1 className="text-3xl font-bold">Usage Analytics</h1>
      {providers.loading && <p>Checking providers…</p>}
      {providers.data?.length === 0 && <p>No providers listed.</p>}
      <ul>{providers.data?.map((p) => <li key={p.provider}>{p.provider} ({p.model ?? "no model"}): {p.status.replace(/_/g, " ")}</li>)}</ul>
      {providers.error && <p role="alert">Provider status unavailable.</p>}
      <div className="flex flex-wrap gap-3">
        <select aria-label="Provider" className={field} value={f.provider} onChange={(e) => set("provider", e.target.value)}><option value="">All providers</option><option>gemini</option><option>groq</option><option>ollama</option></select>
        <input aria-label="From date" type="date" className={field} value={f.start} onChange={(e) => set("start", e.target.value)} />
        <input aria-label="To date" type="date" className={field} value={f.end} onChange={(e) => set("end", e.target.value)} />
      </div>
      {badRange ? <p role="alert">The From date must be on or before the To date.</p>
        : <Report key={`${q}&${page}`} query={q.toString()} page={page} setPage={setPage} />}
    </div>
  );
}
