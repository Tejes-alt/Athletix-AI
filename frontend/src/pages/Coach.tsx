import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Trash2 } from "lucide-react";
import { Markdown } from "../components/Markdown";
import { ComparisonTable, type Comparison } from "../components/ComparisonTable";
import { Evidence, Origin, type Feedback } from "../components/Evidence";
import { ErrorNote, Loading, PageHeader } from "../components/ui";

type M = { role: string; content: string; timestamp: string; provider?: string; model?: string; feedback?: Feedback; comparison?: Comparison };
type C = { conversation_id: string; title: string; sport: string };
type A = { assessment_id: string; created_at: string; technique?: string };

const prompts = ["Explain my latest squat assessment.", "What technique issues should I prioritise?", "Explain my knee and hip angles.", "What should I improve in my next session?"];
const compareText = "Explain the differences between these two assessments.";
async function api<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch("/api/v1/" + url, { ...init, signal: AbortSignal.timeout(120000) }).catch((e: Error) => {
    throw new Error(e.name === "TimeoutError" ? "The request timed out. Check your conversations before retrying." : "The server cannot be reached.");
  });
  if (r.status === 204) return undefined as T;
  const body = await r.json().catch(() => null);
  if (!r.ok || body === null) throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${r.status})`);
  return body;
}
const label = (a: A) => `${(a.technique ?? "squat").replace(/^./, (c) => c.toUpperCase())}, ${new Date(a.created_at).toLocaleString()}`;

/** True when the previous reply already showed exactly this table. */
function sameAsBefore(all: M[], i: number) {
  const prior = all.slice(0, i).reverse().find((m) => m.role !== "user")?.comparison;
  return !!prior && JSON.stringify([prior.angles, prior.earlier, prior.later]) === JSON.stringify([all[i].comparison?.angles, all[i].comparison?.earlier, all[i].comparison?.later]);
}

export function Coach() {
  const wanted = useSearchParams()[0].get("compare")?.split(",") ?? [];
  const [list, setList] = useState<C[]>();
  const [past, setPast] = useState<A[]>([]);
  const [listError, setListError] = useState("");
  const [pastError, setPastError] = useState("");
  const [id, setId] = useState<string>();
  const [messages, setMessages] = useState<M[]>([]);
  const [hidden, setHidden] = useState(0);
  const [text, setText] = useState(wanted.length === 2 ? compareText : "");
  const [sport, setSport] = useState("fitness");
  const [mode, setMode] = useState<"one" | "two">(wanted.length === 2 ? "two" : "one");
  const [assessment, setAssessment] = useState("");
  const [first, setFirst] = useState(wanted[0] ?? "");
  const [second, setSecond] = useState(wanted[1] ?? "");
  const [error, setError] = useState<{ text: string; send?: boolean }>();
  const [busy, setBusy] = useState<"" | "send" | "open" | "delete">("");
  const lock = useRef(false);
  const latestMessage = useRef<HTMLElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);

  const load = () => { setListError(""); return api<C[]>("coach/conversations").then(setList).catch((e: Error) => setListError(e.message)); };
  const loadPast = () => { setPastError(""); return api<A[]>("analysis/history").then(setPast).catch((e: Error) => setPastError(e.message)); };
  useEffect(() => { load(); loadPast(); }, []);
  useEffect(() => { latestMessage.current?.scrollIntoView({ block: "nearest" }); }, [messages.length]);

  /** One request at a time: the ref blocks a second click or shortcut before React re-renders. */
  async function guard(kind: "send" | "open" | "delete", job: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true; setBusy(kind); setError(undefined);
    try { await job(); } catch (e) { setError({ text: (e as Error).message, send: kind === "send" }); }
    lock.current = false; setBusy("");
  }
  const clearContext = () => { setAssessment(""); setFirst(""); setSecond(""); setMode("one"); };
  const fresh = () => { setId(undefined); setMessages([]); setHidden(0); clearContext(); setError(undefined); box.current?.focus(); };
  const open = (c: C) => guard("open", async () => {
    const d = await api<{ messages: M[]; total_messages?: number }>(`coach/conversations/${c.conversation_id}`);
    setId(c.conversation_id); setSport(c.sport); clearContext(); setMessages(d.messages); setHidden(Math.max(0, (d.total_messages ?? 0) - d.messages.length));
  });
  const remove = (key: string) => window.confirm("Delete this conversation?") && guard("delete", async () => {
    await api(`coach/conversations/${key}`, { method: "DELETE" }); if (key === id) fresh(); await load();
  });
  const pairReady = !!first && !!second && first !== second;
  const ready = !!text.trim() && (mode === "one" || pairReady);
  const send = () => ready && guard("send", async () => {
    const context = mode === "two" ? { compare_ids: [first, second] } : { assessment_id: assessment || undefined };
    const r = await api<{ conversation_id: string; message: M }>("coach/chat", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, sport, conversation_id: id, ...context }) });
    setMessages((m) => [...m, { role: "user", content: text, timestamp: new Date().toISOString() }, r.message]);
    setId(r.conversation_id); setText((draft) => (draft === text ? "" : draft)); load(); // keep anything typed while waiting
  });

  const newest = [...past].sort((a, b) => b.created_at.localeCompare(a.created_at));
  const usePrompt = (p: string) => { setText(p); setSport("fitness"); clearContext(); setAssessment(newest[0].assessment_id); box.current?.focus(); };
  const useCompare = () => { setText(compareText); setSport("fitness"); setMode("two"); setAssessment(""); setFirst(newest[1].assessment_id); setSecond(newest[0].assessment_id); box.current?.focus(); };
  const attached = past.find((a) => a.assessment_id === assessment);
  const options = <>{past.map((a) => <option key={a.assessment_id} value={a.assessment_id}>{label(a)}</option>)}</>;

  return (
    <div className="space-y-5">
      <PageHeader title="AI Coach" actions={<button type="button" disabled={!!busy} onClick={fresh} className="btn-primary">New conversation</button>}>General AI guidance, not professional or medical advice.</PageHeader>
      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-5 lg:grid-cols-[16rem_minmax(0,1fr)]">
        <aside aria-labelledby="conversations" className="card order-2 lg:order-none">
          <h2 id="conversations" className="text-xl">Conversations</h2>
          {listError ? <ErrorNote onRetry={load}>{listError}</ErrorNote> : !list ? <Loading>Loading conversations…</Loading> : list.length === 0 && <p className="text-muted">No conversations yet.</p>}
          <ul className="mt-2 max-h-[60vh] space-y-1 overflow-y-auto p-1">{list?.map((c) => <li key={c.conversation_id} className="flex gap-1">
            <button type="button" disabled={!!busy} onClick={() => open(c)} title={c.title} aria-current={c.conversation_id === id ? "true" : undefined}
              className={`min-w-0 flex-1 truncate rounded-md px-2 text-left hover:bg-raised ${c.conversation_id === id ? "bg-raised text-cyan" : ""}`}>{c.title}</button>
            <button type="button" disabled={!!busy} aria-label={`Delete ${c.title}`} title="Delete conversation" onClick={() => remove(c.conversation_id)} className="w-11 shrink-0 rounded-md text-muted hover:bg-raised hover:text-red-300"><Trash2 size={16} className="mx-auto" aria-hidden /></button></li>)}</ul>
        </aside>
        <div className="min-w-0 space-y-4">
          {!id && messages.length === 0 && <div className="card space-y-3">
            <p>Pick a sport and ask a question to start.</p>
            {pastError ? <ErrorNote onRetry={loadPast}>Saved assessments could not be loaded: {pastError}</ErrorNote>
              : !newest.length && <p className="text-sm text-muted">Complete a squat assessment to unlock assessment prompts. <Link className="link" to="/lab/new">Analyse a squat</Link></p>}
            {newest.length > 0 && <div className="flex flex-wrap gap-2">{prompts.map((p) => <button key={p} type="button" className="btn-secondary text-left text-sm" onClick={() => usePrompt(p)}>{p}</button>)}
              {newest.length > 1 && <button type="button" className="btn-secondary text-left text-sm" onClick={useCompare}>Explain the differences between my two latest assessments.</button>}</div>}
          </div>}
          {hidden > 0 && <p className="text-sm text-muted">Showing the latest {messages.length} messages; {hidden} older ones are not shown.</p>}
          <div role="log" aria-label="Conversation" className="space-y-3">
            {messages.map((m, i) => (
              <article key={i} ref={i === messages.length - 1 ? latestMessage : undefined} aria-label={m.role === "user" ? "You" : "Coach"}
                className={m.role === "user" ? "ml-auto w-fit max-w-full whitespace-pre-wrap break-words rounded-xl bg-cyan/15 p-3 sm:max-w-lg" : "max-w-3xl space-y-3 rounded-xl border border-line bg-panel p-4"}>
                {m.role === "user" ? m.content : <><Evidence feedback={m.feedback} /><Markdown text={m.content} /></>}
                {m.comparison && (sameAsBefore(messages, i)
                  ? <details><summary className="cursor-pointer py-2 font-bold">Measured comparison (unchanged)</summary><ComparisonTable result={m.comparison} name={`Joint angle comparison, message ${i + 1}`} /></details>
                  : <section><h3 className="mb-1 font-bold">Measured comparison</h3><ComparisonTable result={m.comparison} name={`Joint angle comparison, message ${i + 1}`} /></section>)}
                {m.feedback && Object.entries(m.feedback).filter(([k, v]) => ["positives", "improvements", "exercises", "coaching_cues", "safety_notes"].includes(k) && v.length).map(([k, v]) => <section key={k} className={k === "safety_notes" ? "border-l-2 border-amber-400 pl-3" : ""}>
                  <h3 className="font-bold capitalize">{k.replace(/_/g, " ")}</h3><ul className="list-disc pl-5">{(v as string[]).map((t, j) => <li key={j}><Markdown inline text={t} />{k !== "safety_notes" && <Origin feedback={m.feedback!} text={t} />}</li>)}</ul></section>)}
                <p className="mt-2 text-xs text-muted">{new Date(m.timestamp).toLocaleString()} {m.provider ? `· ${m.provider} (${m.model})` : m.role !== "user" && m.comparison ? "· Written by the app, no AI model used" : ""}</p>
              </article>
            ))}
          </div>
          {busy && <Loading>{busy === "open" ? "Loading conversation…" : busy === "delete" ? "Deleting…" : "Coach is working…"}</Loading>}
          {error && <ErrorNote>{error.text}</ErrorNote>}
          <form className="card space-y-3" aria-label="Ask the coach" onSubmit={(e) => { e.preventDefault(); send(); }}>
            <div className="flex flex-wrap items-end gap-3">
              <label className="text-sm text-muted">Sport<select aria-label="Sport" disabled={!!id} value={sport} onChange={(e) => setSport(e.target.value)} className="ml-2 capitalize">{["cricket", "badminton", "basketball", "tennis", "fitness", "yoga"].map((s) => <option key={s}>{s}</option>)}</select></label>
              <fieldset className="flex min-w-0 flex-wrap gap-4"><legend className="sr-only">Assessment context</legend>
                {([["one", "One assessment"], ["two", "Compare two"]] as const).map(([v, t]) => <label key={v} className="flex min-h-[2.75rem] items-center gap-2"><input type="radio" name="context" checked={mode === v} onChange={() => setMode(v)} className="min-h-0 accent-cyan" />{t}</label>)}
              </fieldset>
            </div>
            {id && <p className="text-xs text-muted">The sport is fixed for a conversation. Start a new conversation to change it.</p>}
            {mode === "one" ? <>
              <select aria-label="Assessment" value={assessment} onChange={(e) => setAssessment(e.target.value)} className="max-w-full"><option value="">No assessment</option>{options}</select>
              {attached && <p className="text-sm text-cyan">Attached: {label(attached)}.</p>}
            </> : <>
              <div className="flex flex-wrap gap-3">
                <select aria-label="First assessment" value={first} onChange={(e) => setFirst(e.target.value)} className="max-w-full"><option value="">First assessment</option>{options}</select>
                <select aria-label="Second assessment" value={second} onChange={(e) => setSecond(e.target.value)} className="max-w-full"><option value="">Second assessment</option>{options}</select>
              </div>
              <p className="text-sm text-muted">{past.length < 2 ? "Save at least two assessments to compare them." : first && first === second ? "Choose two different assessments." : pairReady ? "The coach will use the measured comparison of these two." : "Choose two assessments to enable Send."} <Link className="link" to="/lab/compare">Open the comparison page</Link></p>
            </>}
            <textarea ref={box} aria-label="Message" maxLength={2000} value={text} onChange={(e) => setText(e.target.value)} className="block w-full py-3" rows={3} placeholder="Ask about technique or training (Ctrl+Enter sends)"
              onKeyDown={(e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); send(); } }} />
            <div className="flex items-center justify-between gap-3"><button type="submit" disabled={!!busy || !ready} className="btn-primary">{error?.send ? "Retry" : "Send"}</button><span className="text-xs text-muted">{text.length}/2000</span></div>
          </form>
        </div>
      </div>
    </div>
  );
}
