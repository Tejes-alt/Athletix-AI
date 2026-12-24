import { useEffect, useState } from "react";
import { ExplainAI } from "../components/ExplainAI";

type A = { assessment_id: string; created_at: string; status: string; confidence: number; saved: boolean; annotated_image?: string;
  landmarks: Record<string, { detected: boolean }>; image: { warnings: string[] }; angles: Record<string, number | null>; positives: string[]; concerns: string[]; next_steps: string[]; limitations: string[] };
const words = (s: string) => s.replace(/_/g, " ");

async function api<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch("/api/v1/analysis/" + url, init);
  const body = await r.json().catch(() => null);
  if (r.status === 204) return body as T;
  if (!r.ok) throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${r.status})`);
  return body;
}

export function Lab() {
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState<string>();
  const [result, setResult] = useState<A>();
  const [past, setPast] = useState<A[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState("Loading history…");
  const load = () => api<A[]>("history").then((a) => { setPast(a); setHistory(a.length ? "" : "No saved assessments yet. Analyse a photo to add one."); }).catch((e: Error) => setHistory(`History could not be loaded: ${e.message}`));
  useEffect(() => { load(); }, []);
  useEffect(() => {
    if (!file) return;
    const u = URL.createObjectURL(file); setPreview(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);
  function pick(f?: File) {
    if (!f || busy) return;
    setResult(undefined);
    const bad = !["image/jpeg", "image/png", "image/webp"].includes(f.type) ? "Use a JPEG, PNG or WebP image" : f.size > 8 * 1024 * 1024 ? "Image exceeds 8 MB" : "";
    setError(bad); setFile(bad ? undefined : f); if (bad) setPreview(undefined);
  }
  async function run(job: () => Promise<A>) {
    setBusy(true); setError("");
    try { setResult(await job()); load(); } catch (e) { setError(e instanceof TypeError ? "The server cannot be reached. Check that the backend is running." : (e as Error).message); }
    setBusy(false);
  }
  const analyse = () => run(() => { const body = new FormData(); body.append("file", file!); return api<A>("squat", { method: "POST", body }); });
  const list = (title: string, items: string[]) => items.length > 0 && (
    <section><h3 className="font-bold">{title}</h3><ul className="list-disc pl-5 text-slate-300">{items.map((t) => <li key={t}>{t}</li>)}</ul></section>);
  return (
    <div className="max-w-5xl space-y-6">
      <h1 className="text-3xl font-bold">Squat analysis</h1>
      <label onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); pick(e.dataTransfer.files[0]); }}
        className="block cursor-pointer rounded-xl border-2 border-dashed border-cyan/40 p-8 text-center focus-within:border-cyan">
        Drop a side-view squat photo here, or choose a file
        <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only" onChange={(e) => pick(e.target.files?.[0])} />
      </label>
      {error && <p role="alert" className="text-red-300">{error}</p>}
      <button disabled={!file || busy} onClick={analyse} className="rounded-lg bg-cyan px-5 py-2 font-bold text-night disabled:opacity-40">{busy ? "Uploading and analysing…" : "Analyse photo"}</button>
      <div className="grid gap-6 md:grid-cols-2">
        {(result?.annotated_image || preview) && <img src={result?.annotated_image || preview} alt={result ? "Photo with detected skeleton" : "Selected photo"} className="max-h-[70vh] w-full self-start rounded-xl object-contain" />}
        {result && <div className="space-y-4">
          <h2 className="text-2xl font-bold capitalize">{words(result.status)}</h2>
          <label className="block">Landmark visibility {Math.round(result.confidence * 100)}%<meter className="block w-full" min={0} max={1} value={result.confidence} /></label>
          {!result.saved && <p className="text-amber-300">This result was not saved because the database is unavailable.</p>}
          <dl className="grid grid-cols-2 gap-2">{Object.entries(result.angles).map(([k, v]) => <div key={k} className="rounded bg-panel p-2"><dt className="capitalize">{words(k)}</dt><dd className="text-xl text-cyan">{v === null ? "Not visible" : `${v.toFixed(0)}°`}</dd></div>)}</dl>
          <p><b>Detected:</b> {Object.keys(result.landmarks).filter((k) => result.landmarks[k].detected).map(words).join(", ") || "none"}</p>
          <p className="text-amber-300"><b>Missing:</b> {Object.keys(result.landmarks).filter((k) => !result.landmarks[k].detected).map(words).join(", ") || "none"}</p>
          {result.saved && <ExplainAI key={result.assessment_id} id={result.assessment_id} />}
          {result.saved && <button className="underline" onClick={async () => { if (!window.confirm("Delete this assessment and its image?")) return; try { await api(result.assessment_id, { method: "DELETE" }); setResult(undefined); load(); } catch (e) { setError((e as Error).message); } }}>Delete assessment</button>}
          {list("What looks good", result.positives)}{list("Things to check", result.concerns)}{list("Image warnings", result.image.warnings)}{list("Next steps", result.next_steps)}{list("Limitations", result.limitations)}
        </div>}
      </div>
      <h2 className="text-xl font-bold">Past assessments</h2>
      {history && <p className="text-slate-300">{history} <button className="underline" onClick={load}>Reload</button></p>}
      <ul>{past.map((a) => <li key={a.assessment_id}><button className="py-1 underline" onClick={() => { setFile(undefined); setPreview(undefined); run(() => api<A>(a.assessment_id)); }}>{new Date(a.created_at).toLocaleString()}, {words(a.status)}</button></li>)}</ul>
    </div>
  );
}
