import { useCallback, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Empty, ErrorNote, Loading, PageHeader } from "../ui";
import { api, percent, primary, secondary, when, words, type Assessment } from "./api";

export function History() {
  const notice = (useLocation().state as { notice?: string } | null)?.notice;
  const [items, setItems] = useState<Assessment[]>();
  const [error, setError] = useState("");
  const load = useCallback(() => { setError(""); setItems(undefined); api<Assessment[]>("history").then(setItems).catch((e: Error) => setError(e.message)); }, []);
  useEffect(load, [load]);
  return (
    <div className="space-y-5">
      <PageHeader title="Assessment history" actions={<><button type="button" className={secondary} disabled={!items && !error} onClick={load}>Reload</button><Link className={primary} to="/lab/new">New assessment</Link></>}>Your 50 most recent saved assessments.</PageHeader>
      {notice && <p role="status" className="text-good">{notice}</p>}
      {error ? <ErrorNote onRetry={load}>History could not be loaded: {error}</ErrorNote>
        : !items ? <Loading>Loading history…</Loading>
        : items.length === 0 ? <Empty>No saved assessments yet. Analyse a photo to add one.</Empty>
        : <ul className="card divide-y divide-line">{[...items].sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)).map((a) => <li key={a.assessment_id}>
          <Link to={`/lab?id=${encodeURIComponent(a.assessment_id)}`} className="grid grid-cols-2 gap-2 rounded px-2 py-3 hover:bg-raised lg:grid-cols-[2fr_1fr_1fr_1fr_auto]">
            <span>{when(a.created_at)}</span><span className="capitalize">{words(a.technique ?? "squat")}</span><span className="capitalize">{words(a.status)}</span>
            <span className="text-muted">Visibility {percent(a.confidence)}</span><span className="text-cyan">Open report</span></Link></li>)}</ul>}
    </div>
  );
}
