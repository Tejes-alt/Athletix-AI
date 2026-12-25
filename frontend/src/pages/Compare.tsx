import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../services/useApi";
import { api, when, words } from "../components/lab/api";
import { ComparisonTable, type Comparison } from "../components/ComparisonTable";
import { Empty, ErrorNote, Loading, PageHeader } from "../components/ui";

export function Compare() {
  const list = useApi<{ assessment_id: string; created_at: string; technique?: string }[]>("/api/v1/analysis/history");
  const [a, setA] = useState(""), [b, setB] = useState("");
  const [result, setResult] = useState<Comparison>();
  const [error, setError] = useState(""), [busy, setBusy] = useState(false);
  const lock = useRef(false);
  async function run() {
    if (lock.current) return;
    lock.current = true; setBusy(true); setError(""); setResult(undefined);
    try { setResult(await api<Comparison>(`compare?${new URLSearchParams({ a, b })}`)); } catch (e) { setError((e as Error).message); }
    lock.current = false; setBusy(false);
  }
  const pick = (label: string, value: string, set: (v: string) => void) => (
    <label className="flex min-w-0 flex-col text-sm text-muted">{label}
      <select aria-label={label} value={value} disabled={busy} className="max-w-full text-base" onChange={(e) => { set(e.target.value); setResult(undefined); setError(""); }}>
        <option value="">Choose…</option>
        {list.data?.map((x) => <option key={x.assessment_id} value={x.assessment_id}>{words(x.technique ?? "assessment").replace(/^./, (c) => c.toUpperCase())}, {when(x.created_at)}</option>)}
      </select></label>);
  return (
    <div className="space-y-5">
      <PageHeader title="Technique Comparison">Measured joint-angle differences between two saved assessments. A difference is not a verdict.</PageHeader>
      {list.loading && <Loading>Loading assessments…</Loading>}
      {list.error && <ErrorNote onRetry={list.reload}>Assessments could not be loaded: {list.error}</ErrorNote>}
      {list.data && list.data.length < 2 && <Empty>Save at least two assessments to compare them. <Link className="link" to="/lab/new">Analyse a squat</Link></Empty>}
      <form className="card flex flex-wrap items-end gap-3" aria-label="Choose assessments" onSubmit={(e) => { e.preventDefault(); run(); }}>
        {pick("First assessment", a, setA)}{pick("Second assessment", b, setB)}
        <button type="submit" className="btn-primary" disabled={busy || !a || !b || a === b}>{busy ? "Comparing…" : "Compare"}</button>
        {a && a === b && <p className="w-full text-sm text-amber-200">Choose two different assessments.</p>}
      </form>
      {error && <ErrorNote onRetry={run}>{error}</ErrorNote>}
      {result && <div className="space-y-4">
        <section className="card" aria-labelledby="result"><div className="flex flex-wrap items-center justify-between gap-3"><h2 id="result">Comparison</h2>
          <Link className="btn-secondary" to={`/coach?compare=${encodeURIComponent(a)},${encodeURIComponent(b)}`}>Discuss with AI Coach</Link></div>
          <ComparisonTable result={result} /></section>
        <div className="grid gap-4 md:grid-cols-2">{([["Earlier", result.earlier], ["Later", result.later]] as const).map(([name, s]) => <section key={name} className="card">
          <h2 className="text-xl">{name} observations</h2><p className="text-sm text-muted">{when(s.created_at)}</p>
          {[...(s.positives ?? []), ...(s.concerns ?? [])].length ? <ul className="mt-2 list-disc pl-5">{[...(s.positives ?? []), ...(s.concerns ?? [])].map((t) => <li key={t}>{t}</li>)}</ul> : <p className="mt-2 text-muted">None recorded.</p>}</section>)}</div>
      </div>}
    </div>);
}
