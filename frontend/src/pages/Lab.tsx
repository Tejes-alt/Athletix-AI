import { useEffect, useRef, useState } from "react";
import { useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { Upload as UploadIcon } from "lucide-react";
import { History } from "../components/lab/History";
import { Report } from "../components/lab/Report";
import { ErrorNote, Loading, PageHeader } from "../components/ui";
import { api, primary, secondary, type Assessment } from "../components/lab/api";

function Saved({ id }: { id: string }) {
  const [a, setA] = useState<Assessment>();
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const c = new AbortController(); setError("");
    api<Assessment>(encodeURIComponent(id), { signal: c.signal }).then(setA).catch((e: Error) => e.name !== "AbortError" && setError(e.message));
    return () => c.abort();
  }, [id, attempt]);
  if (error) return <div className="space-y-5"><PageHeader title="Assessment report" /><ErrorNote onRetry={() => setAttempt(attempt + 1)}>{error}</ErrorNote></div>;
  return a ? <Report a={a} /> : <Loading>Loading assessment…</Loading>;
}

function NewAssessment() {
  const go = useNavigate();
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState("");
  const [result, setResult] = useState<Assessment>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [over, setOver] = useState(false);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  useEffect(() => {
    if (!file) { setPreview(""); return; }
    const u = URL.createObjectURL(file); setPreview(u);
    return () => URL.revokeObjectURL(u);
  }, [file]);
  function pick(f?: File) {
    if (!f || busy) return;
    const bad = !["image/jpeg", "image/png", "image/webp"].includes(f.type) ? "Use a JPEG, PNG or WebP image" : f.size > 8 * 1024 * 1024 ? "Image exceeds 8 MB" : "";
    setError(bad); setFile(bad ? undefined : f);
  }
  async function analyse() {
    if (!file) return;
    setBusy(true); setError("");
    const body = new FormData(); body.append("file", file);
    try {
      const a = await api<Assessment>("squat", { method: "POST", body });
      if (!alive.current) return;
      if (a.saved) go(`/lab?id=${encodeURIComponent(a.assessment_id)}`); else setResult(a);
    } catch (e) { setError((e as Error).message); }
    setBusy(false);
  }
  if (result) return <Report a={result} onAnother={() => { setResult(undefined); setFile(undefined); }} />;
  return (
    <div className="space-y-4">
      <PageHeader title="Squat analysis">Upload one side-view photo to measure joint angles. Nothing is sent until you start the analysis.</PageHeader>
      <div className="grid items-start gap-6 lg:grid-cols-[3fr_2fr]">
        <label onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]); }}
          className={`flex min-h-[20rem] cursor-pointer rounded-xl flex-col items-center justify-center gap-3 border-2 border-dashed p-4 text-center transition-colors focus-within:border-cyan focus-within:outline focus-within:outline-2 focus-within:outline-cyan ${over ? "border-cyan bg-raised" : "border-edge bg-panel"}`}>
          {preview ? <img src={preview} alt="Selected photo preview" className="max-h-[60vh] w-full object-contain" /> : <><UploadIcon size={32} className="text-cyan" aria-hidden /><span className="text-xl">Drop a photo here, or browse</span></>}
          <span className="text-sm text-muted">{preview ? "Click or drop another photo to replace it" : "JPEG, PNG or WebP, up to 8 MB"}</span>
          <input type="file" disabled={busy} accept="image/jpeg,image/png,image/webp" className="sr-only" aria-label="Choose a squat photo" onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ""; }} />
        </label>
        <div className="card space-y-4">
          <ul className="list-disc pl-5 text-slate-300"><li>Stand side-on to the camera.</li><li>Keep your whole body in the frame.</li><li>Use even light and a clear background.</li></ul>
          {file && <p className="break-all">{file.name} <span className="text-muted">({(file.size / 1024 / 1024).toFixed(2)} MB)</span></p>}
          {error && <ErrorNote>{error}</ErrorNote>}
          {busy && <Loading>Uploading and analysing your photo…</Loading>}
          <div className="flex flex-wrap gap-2">
            <button className={primary} disabled={!file || busy} onClick={analyse}>{error && file ? "Retry analysis" : "Analyse photo"}</button>
            {file && <button className={secondary} disabled={busy} onClick={() => { setFile(undefined); setError(""); }}>Remove photo</button>}
          </div>
        </div>
      </div>
    </div>
  );
}

export function Lab() {
  const { pathname, key } = useLocation();
  const id = useSearchParams()[0].get("id");
  if (pathname === "/lab/history") return <History />;
  return id ? <Saved key={id} id={id} /> : <NewAssessment key={key} />;
}
