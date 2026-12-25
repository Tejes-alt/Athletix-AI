import { Link } from "react-router-dom";
import { useApi } from "../services/useApi";
import type { Health, Sport } from "../types/api";
import { Empty, ErrorNote, Loading, PageHeader } from "../components/ui";

type A = { assessment_id: string; created_at: string; status: string; confidence: number; angles: Record<string, number | null> };
const words = (s: string) => s.replace(/_/g, " ");
const services: Record<string, string> = { mongodb: "MongoDB", chromadb: "ChromaDB (not used by any feature yet)" };

export function Dashboard() {
  const history = useApi<A[]>("/api/v1/analysis/history");
  const sports = useApi<Sport[]>("/api/v1/sports");
  const health = useApi<Health>("/health");
  const all = [...(history.data ?? [])].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at));
  const last = all[0];
  return (
    <div className="space-y-5">
      <PageHeader title="Athlete command centre" actions={<><Link to="/coach" className="btn-secondary">Ask the AI Coach</Link><Link to="/lab/new" className="btn-primary">Analyse a squat</Link></>} />
      <section aria-labelledby="latest" className="card">
        <h2 id="latest">Latest assessment</h2>
        {history.loading && <Loading>Loading assessments…</Loading>}
        {history.error && <ErrorNote onRetry={history.reload}>Assessments could not be loaded ({history.error}). Check the backend.</ErrorNote>}
        {history.data && !last && <Empty>No saved assessments yet. Upload a side-view squat photo to see your joint angles here.</Empty>}
        {last && <>
          <p className="text-muted">{new Date(last.created_at).toLocaleString()}, {words(last.status)}, landmark visibility {Math.round(last.confidence * 100)}%</p>
          <dl className="mt-4 grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">{Object.entries(last.angles).map(([k, v]) => (
            <div key={k} className="border-l-2 border-cyan pl-3"><dt className="capitalize text-muted">{words(k)}</dt>
              <dd className="font-display text-4xl tabular-nums">{v === null ? <span className="text-xl">Not visible</span> : `${v.toFixed(0)}°`}</dd></div>))}</dl>
          <Link to={`/lab?id=${encodeURIComponent(last.assessment_id)}`} className="link mt-3 inline-block py-2">Open latest report</Link>
        </>}
      </section>
      <div className="grid items-start gap-5 lg:grid-cols-[2fr_1fr]">
        <section className="card" aria-labelledby="recent"><h2 id="recent">Recent activity</h2>
          {history.data && all.length === 0 && <p className="text-muted">Nothing to list.</p>}
          {history.loading && <p className="text-muted">Waiting for history…</p>}
          <ul className="divide-y divide-line">{all.slice(0, 5).map((a) => <li key={a.assessment_id}><Link to={`/lab?id=${encodeURIComponent(a.assessment_id)}`} className="flex justify-between gap-3 rounded px-2 py-3 hover:bg-raised"><span>{new Date(a.created_at).toLocaleString()}</span><span className="capitalize text-muted">{words(a.status)}</span></Link></li>)}</ul>
          {all.length > 0 && <Link to="/lab/history" className="link inline-block py-2">Open assessment history</Link>}
        </section>
        <div className="space-y-5">
          <section className="card" aria-labelledby="sports"><h2 id="sports">Sports analysis</h2>
            {sports.error ? <ErrorNote onRetry={sports.reload}>Could not load sports.</ErrorNote> : !sports.data && <Loading>Loading sports…</Loading>}
            <ul>{sports.data?.map((s) => <li key={s.slug} className="flex justify-between gap-3 py-1"><span>{s.name}</span><span className={s.analysis_available ? "text-good" : "text-muted"}>{s.analysis_available ? "Squat ready" : "Coming soon"}</span></li>)}</ul>
          </section>
          <section className="card" aria-labelledby="status"><h2 id="status">System status</h2>
            {health.error ? <ErrorNote onRetry={health.reload}>Backend unreachable.</ErrorNote> : !health.data ? <Loading>Checking…</Loading>
              : <ul>{Object.entries(health.data.services).map(([k, v]) => <li key={k} className="flex justify-between gap-3 py-1"><span>{services[k] ?? k}</span><span className={v ? "text-good" : "text-amber-200"}>{v ? "Connected" : "Unavailable"}</span></li>)}</ul>}
          </section>
        </div>
      </div>
    </div>
  );
}
