import { useEffect, useState } from "react";

type M = { role: string; content: string; timestamp: string; provider?: string; model?: string; feedback?: Record<string, string | string[]> };
type C = { conversation_id: string; title: string; sport: string };
type A = { assessment_id: string; created_at: string };

async function api<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch("/api/v1/" + url, init);
  if (r.status === 204) return undefined as T;
  const body = await r.json().catch(() => null);
  if (!r.ok) throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${r.status})`);
  return body;
}

export function Coach() {
  const [list, setList] = useState<C[]>();
  const [past, setPast] = useState<A[]>([]);
  const [id, setId] = useState<string>();
  const [messages, setMessages] = useState<M[]>([]);
  const [text, setText] = useState("");
  const [sport, setSport] = useState("fitness");
  const [assessment, setAssessment] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const fail = (e: Error) => setError(e.message);
  const load = () => api<C[]>("coach/conversations").then(setList).catch(fail);
  useEffect(() => { load(); api<A[]>("analysis/history").then(setPast).catch(fail); }, []);
  async function guard(job: () => Promise<void>) {
    setBusy(true); setError("");
    try { await job(); } catch (e) { fail(e as Error); }
    setBusy(false);
  }
  const fresh = () => { setId(undefined); setMessages([]); setAssessment(""); setError(""); };
  const open = (c: C) => guard(async () => { const d = await api<{ messages: M[] }>(`coach/conversations/${c.conversation_id}`); setId(c.conversation_id); setSport(c.sport); setAssessment(""); setMessages(d.messages); });
  const remove = (key: string) => window.confirm("Delete this conversation?") && guard(async () => { await api(`coach/conversations/${key}`, { method: "DELETE" }); if (key === id) fresh(); await load(); });
  const send = () => guard(async () => {
    const r = await api<{ conversation_id: string; message: M }>("coach/chat", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, sport, conversation_id: id, assessment_id: assessment || undefined }) });
    setMessages((m) => [...m, { role: "user", content: text, timestamp: new Date().toISOString() }, r.message]);
    setId(r.conversation_id); setText(""); await load();
  });
  return (
    <div className="grid gap-6 md:grid-cols-[14rem_1fr]">
      <aside className="space-y-2">
        <button disabled={busy} onClick={fresh} className="rounded-lg bg-cyan px-4 py-2 font-bold text-night">New conversation</button>
        {!list && !error && <p>Loading conversations…</p>}
        {list?.length === 0 && <p>No conversations yet.</p>}
        {list?.map((c) => <div key={c.conversation_id} className="flex gap-2"><button disabled={busy} onClick={() => open(c)} className={`flex-1 truncate text-left ${c.conversation_id === id ? "text-cyan" : ""}`}>{c.title}</button><button disabled={busy} aria-label={`Delete ${c.title}`} onClick={() => remove(c.conversation_id)}>×</button></div>)}
      </aside>
      <div className="min-w-0 space-y-4">
        <h1 className="text-3xl font-bold">AI Coach</h1>
        <p className="text-slate-300">General AI guidance, not professional or medical advice.</p>
        {!id && messages.length === 0 && <p>Pick a sport and ask a question to start.</p>}
        {messages.map((m, i) => (
          <div key={i} className={`rounded-xl p-3 ${m.role === "user" ? "ml-auto max-w-lg bg-cyan/15" : "bg-panel"}`}>
            <p className="whitespace-pre-wrap">{m.content}</p>
            {m.feedback && Object.entries(m.feedback).filter(([k, v]) => k !== "summary" && v.length).map(([k, v]) => <section key={k}><h3 className="mt-2 font-bold capitalize">{k.replace(/_/g, " ")}</h3><ul className="list-disc pl-5">{(v as string[]).map((t, j) => <li key={j}>{t}</li>)}</ul></section>)}
            <p className="mt-1 text-xs text-slate-400">{new Date(m.timestamp).toLocaleString()} {m.provider && `· ${m.provider} (${m.model})`}</p>
          </div>
        ))}
        {busy && <p role="status">Loading…</p>}
        {error && <p role="alert" className="text-red-300">{error}</p>}
        <div className="flex flex-wrap gap-2">
          <select aria-label="Sport" disabled={!!id} value={sport} onChange={(e) => setSport(e.target.value)} className="rounded bg-panel p-2 capitalize">{["cricket", "badminton", "basketball", "tennis", "fitness", "yoga"].map((s) => <option key={s}>{s}</option>)}</select>
          <select aria-label="Assessment" value={assessment} onChange={(e) => setAssessment(e.target.value)} className="rounded bg-panel p-2"><option value="">No assessment</option>{past.map((a) => <option key={a.assessment_id} value={a.assessment_id}>Squat, {new Date(a.created_at).toLocaleString()}</option>)}</select>
        </div>
        <textarea aria-label="Message" maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} className="w-full rounded-xl bg-panel p-3" rows={3} />
        <button disabled={busy || !text.trim()} onClick={send} className="rounded-lg bg-cyan px-5 py-2 font-bold text-night disabled:opacity-40">{error ? "Retry" : "Send"}</button>
      </div>
    </div>
  );
}
