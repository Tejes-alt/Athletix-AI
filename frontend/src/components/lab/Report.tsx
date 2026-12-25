import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Check, X } from "lucide-react";
import { ExplainAI } from "../ExplainAI";
import { ErrorNote, PageHeader } from "../ui";
import { api, percent, primary, secondary, when, words, type Assessment } from "./api";

export function Report({ a, onAnother }: { a: Assessment; onAnother?: () => void }) {
  const go = useNavigate();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);
  async function remove() {
    if (lock.current) return;
    if (!window.confirm("Delete this assessment and its image?")) return;
    lock.current = true; setBusy(true); setError("");
    try { await api(a.assessment_id, { method: "DELETE" }); go("/lab/history", { replace: true, state: { notice: "Assessment deleted." } }); }
    catch (e) { setError((e as Error).message); setBusy(false); lock.current = false; }
  }
  const lists: [string, string[] | undefined][] = [["What looks good", a.positives], ["Things to check", a.concerns], ["Recommended next steps", a.next_steps], ["Image warnings", a.image?.warnings], ["Analysis limitations", a.limitations]];
  const facts = [["Status", words(a.status)], ["Analysed", when(a.created_at)], ["Landmark visibility", percent(a.confidence)], ["Saved", a.saved ? "Yes" : "No"]];
  return (
    <article className="space-y-6">
      <PageHeader title={`${words(a.technique ?? "squat").replace(/^./, (c) => c.toUpperCase())} report`}
        actions={onAnother ? <button type="button" className={primary} onClick={onAnother}>Start another analysis</button> : <><Link className={secondary} to="/lab/history">Back to history</Link><Link className={primary} to="/lab/new">Start another analysis</Link></>}>
        <span className="capitalize">{a.sport}</span>, one side-view photo</PageHeader>
      <dl className="card grid grid-cols-2 gap-4 md:grid-cols-4">{facts.map(([k, v]) => <div key={k}><dt className="text-sm text-muted">{k}</dt><dd className="first-letter:uppercase">{v}</dd></div>)}</dl>
      {!a.saved && <p role="alert" className="text-amber-300">This result was not saved because the database is unavailable. It will be lost if you leave this page.</p>}
      <div className="grid items-start gap-6 lg:grid-cols-[3fr_2fr]">
        <figure className="rounded-xl border border-line bg-black/40 p-2">
          {a.annotated_image ? <img src={a.annotated_image} alt="Submitted squat photo with the detected pose drawn on it" className="mx-auto max-h-[75vh] w-full object-contain" />
            : <p className="p-10 text-center text-muted">No annotated image is available for this assessment.</p>}
          <figcaption className="pt-2 text-sm text-muted">Pose detected by computer vision</figcaption>
        </figure>
        <section className="card"><h2 className="text-2xl">Joint angles</h2>
          <dl className="divide-y divide-line">{Object.entries(a.angles ?? {}).map(([k, v]) => <div key={k} className="flex items-baseline justify-between gap-3 py-2"><dt className="capitalize">{words(k)}</dt>
            <dd className={v === null ? "text-amber-300" : "font-display text-3xl tabular-nums text-cyan"}>{v === null ? "Not visible" : `${v.toFixed(0)}°`}</dd></div>)}</dl>
          <h2 className="mt-6 text-2xl">Landmarks</h2>
          <ul className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">{Object.entries(a.landmarks ?? {}).map(([k, l]) => <li key={k} className={`flex items-center gap-2 py-1 ${l.detected ? "" : "text-amber-300"}`}>
            {l.detected ? <Check size={16} className="text-good" aria-hidden /> : <X size={16} aria-hidden />}<span className="capitalize">{words(k)}</span>
            <span className="ml-auto text-sm text-muted">{l.detected ? percent(l.visibility) : "Not detected"}</span></li>)}</ul>
        </section>
      </div>
      <div className="grid gap-6 md:grid-cols-2">{lists.map(([title, items]) => !!items?.length && <section key={title} className="card"><h2 className="text-xl">{title}</h2><ul className="list-disc pl-5 text-slate-300">{items.map((t) => <li key={t}>{t}</li>)}</ul></section>)}</div>
      {a.saved && <section className="card border-l-2 border-l-violet"><h2 className="mb-2 text-2xl">AI explanation</h2><ExplainAI key={a.assessment_id} id={a.assessment_id} /></section>}
      <p className="text-sm text-muted">Automated and AI-generated coaching is not a substitute for evaluation by a qualified professional.</p>
      {error && <ErrorNote>{error}</ErrorNote>}
      {a.saved && <button type="button" disabled={busy} onClick={remove} className={`${secondary} text-red-300`}>{busy ? "Deleting…" : "Delete assessment"}</button>}
    </article>
  );
}
