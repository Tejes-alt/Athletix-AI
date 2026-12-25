import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Bot, MessageSquarePlus, Send, Trash2 } from "lucide-react";
import { Markdown } from "../components/Markdown";
import { ComparisonTable, type Comparison } from "../components/ComparisonTable";
import { Evidence, Origin, type Feedback } from "../components/Evidence";
import { Badge, ErrorNote, Loading, PageHeader } from "../components/ui";

type M = {
  role: string;
  content: string;
  timestamp: string;
  provider?: string;
  model?: string;
  feedback?: Feedback;
  comparison?: Comparison;
};
type C = { conversation_id: string; title: string; sport: string };
type A = { assessment_id: string; created_at: string; technique?: string };

const prompts = [
  "Explain my latest squat assessment.",
  "What technique issues should I prioritise?",
  "Explain my knee and hip angles.",
  "What should I improve in my next session?",
];
const compareText = "Explain the differences between these two assessments.";

async function api<T>(url: string, init?: RequestInit): Promise<T> {
  const r = await fetch("/api/v1/" + url, { ...init, signal: AbortSignal.timeout(120000) }).catch((e: Error) => {
    throw new Error(
      e.name === "TimeoutError"
        ? "The request timed out. Check your conversations before retrying."
        : "The server cannot be reached.",
    );
  });
  if (r.status === 204) return undefined as T;
  const body = await r.json().catch(() => null);
  if (!r.ok || body === null) throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${r.status})`);
  return body;
}

const label = (a: A) => `${(a.technique ?? "squat").replace(/^./, (c) => c.toUpperCase())}, ${new Date(a.created_at).toLocaleString()}`;

function sameAsBefore(all: M[], i: number) {
  const prior = all.slice(0, i).reverse().find((m) => m.role !== "user")?.comparison;
  return (
    !!prior &&
    JSON.stringify([prior.angles, prior.earlier, prior.later]) ===
      JSON.stringify([all[i].comparison?.angles, all[i].comparison?.earlier, all[i].comparison?.later])
  );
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

  const load = () => {
    setListError("");
    return api<C[]>("coach/conversations").then(setList).catch((e: Error) => setListError(e.message));
  };
  const loadPast = () => {
    setPastError("");
    return api<A[]>("analysis/history").then(setPast).catch((e: Error) => setPastError(e.message));
  };
  useEffect(() => {
    load();
    loadPast();
  }, []);
  useEffect(() => {
    latestMessage.current?.scrollIntoView({ block: "nearest" });
  }, [messages.length]);

  async function guard(kind: "send" | "open" | "delete", job: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(kind);
    setError(undefined);
    try {
      await job();
    } catch (e) {
      setError({ text: (e as Error).message, send: kind === "send" });
    }
    lock.current = false;
    setBusy("");
  }

  const clearContext = () => {
    setAssessment("");
    setFirst("");
    setSecond("");
    setMode("one");
  };
  const fresh = () => {
    setId(undefined);
    setMessages([]);
    setHidden(0);
    clearContext();
    setError(undefined);
    box.current?.focus();
  };
  const open = (c: C) =>
    guard("open", async () => {
      const d = await api<{ messages: M[]; total_messages?: number }>(`coach/conversations/${c.conversation_id}`);
      setId(c.conversation_id);
      setSport(c.sport);
      clearContext();
      setMessages(d.messages);
      setHidden(Math.max(0, (d.total_messages ?? 0) - d.messages.length));
    });
  const remove = (key: string) =>
    window.confirm("Delete this conversation?") &&
    guard("delete", async () => {
      await api(`coach/conversations/${key}`, { method: "DELETE" });
      if (key === id) fresh();
      await load();
    });

  const pairReady = !!first && !!second && first !== second;
  const ready = !!text.trim() && (mode === "one" || pairReady);
  const send = () =>
    ready &&
    guard("send", async () => {
      const context = mode === "two" ? { compare_ids: [first, second] } : { assessment_id: assessment || undefined };
      const r = await api<{ conversation_id: string; message: M }>("coach/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text, sport, conversation_id: id, ...context }),
      });
      setMessages((m) => [...m, { role: "user", content: text, timestamp: new Date().toISOString() }, r.message]);
      setId(r.conversation_id);
      setText((draft) => (draft === text ? "" : draft));
      load();
    });

  const newest = [...past].sort((a, b) => b.created_at.localeCompare(a.created_at));
  const usePrompt = (p: string) => {
    setText(p);
    setSport("fitness");
    clearContext();
    setAssessment(newest[0].assessment_id);
    box.current?.focus();
  };
  const useCompare = () => {
    setText(compareText);
    setSport("fitness");
    setMode("two");
    setAssessment("");
    setFirst(newest[1].assessment_id);
    setSecond(newest[0].assessment_id);
    box.current?.focus();
  };
  const attached = past.find((a) => a.assessment_id === assessment);
  const options = (
    <>
      {past.map((a) => (
        <option key={a.assessment_id} value={a.assessment_id}>
          {label(a)}
        </option>
      ))}
    </>
  );

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Coaching Intelligence"
        title="AI Coach"
        actions={
          <button type="button" disabled={!!busy} onClick={fresh} className="btn-primary">
            <MessageSquarePlus size={16} aria-hidden="true" />
            New conversation
          </button>
        }
      >
        General AI guidance grounded in your measured assessments and knowledge sources — not professional or medical advice.
      </PageHeader>

      <div className="grid grid-cols-[minmax(0,1fr)] items-start gap-5 lg:grid-cols-[17rem_minmax(0,1fr)]">
        {/* Conversation History Rail */}
        <aside aria-labelledby="conversations" className="card order-2 space-y-3 lg:order-none">
          <div className="flex items-center justify-between border-b border-line pb-2.5">
            <h2 id="conversations" className="font-display text-sm font-semibold uppercase tracking-wider text-muted">
              Conversations
            </h2>
            {list && <span className="font-mono text-[11px] text-muted">{list.length}</span>}
          </div>
          {listError ? (
            <ErrorNote onRetry={load}>{listError}</ErrorNote>
          ) : !list ? (
            <Loading>Loading conversations…</Loading>
          ) : (
            list.length === 0 && <p className="py-4 text-center text-xs text-muted">No conversations yet.</p>
          )}
          <ul className="max-h-[60vh] space-y-1 overflow-y-auto pr-1">
            {list?.map((c) => (
              <li key={c.conversation_id} className="flex items-center gap-1">
                <button
                  type="button"
                  disabled={!!busy}
                  onClick={() => open(c)}
                  title={c.title}
                  aria-current={c.conversation_id === id ? "true" : undefined}
                  className={`min-h-[2.4rem] min-w-0 flex-1 truncate rounded-lg border px-2.5 text-left text-sm transition-colors ${
                    c.conversation_id === id
                      ? "border-lime/25 bg-lime-soft text-lime"
                      : "border-transparent text-ink hover:bg-elevated"
                  }`}
                >
                  {c.title}
                </button>
                <button
                  type="button"
                  disabled={!!busy}
                  aria-label={`Delete ${c.title}`}
                  title="Delete conversation"
                  onClick={() => remove(c.conversation_id)}
                  className="inline-flex min-h-[2.4rem] w-10 shrink-0 items-center justify-center rounded-lg text-muted transition-colors hover:bg-danger/10 hover:text-danger"
                >
                  <Trash2 size={15} aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        </aside>

        {/* Conversational Stream */}
        <div className="min-w-0 space-y-4">
          {!id && messages.length === 0 && (
            <div className="card space-y-4 bg-gradient-to-br from-surface via-surface to-obsidian">
              <div className="flex items-start gap-3">
                <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-lime/25 bg-lime-soft text-lime">
                  <Bot size={18} aria-hidden="true" />
                </span>
                <div>
                  <p className="font-display text-base font-semibold text-ink">Ready for technique &amp; training questions</p>
                  <p className="text-sm text-muted">Pick a sport and ask a question to start.</p>
                </div>
              </div>
              {pastError ? (
                <ErrorNote onRetry={loadPast}>Saved assessments could not be loaded: {pastError}</ErrorNote>
              ) : (
                !newest.length && (
                  <p className="rounded-lg border border-dashed border-line bg-obsidian/50 p-3 text-xs text-muted">
                    Complete a squat assessment to unlock assessment prompts.{" "}
                    <Link className="link" to="/lab/new">
                      Analyse a squat
                    </Link>
                  </p>
                )
              )}
              {newest.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {prompts.map((p) => (
                    <button key={p} type="button" className="btn-secondary min-h-[2.35rem] text-left text-xs" onClick={() => usePrompt(p)}>
                      {p}
                    </button>
                  ))}
                  {newest.length > 1 && (
                    <button type="button" className="btn-secondary min-h-[2.35rem] text-left text-xs" onClick={useCompare}>
                      Explain the differences between my two latest assessments.
                    </button>
                  )}
                </div>
              )}
            </div>
          )}

          {hidden > 0 && (
            <p className="font-mono text-xs text-muted">
              Showing the latest {messages.length} messages; {hidden} older ones are not shown.
            </p>
          )}

          <div role="log" aria-label="Conversation" className="space-y-4">
            {messages.map((m, i) => (
              <article
                key={i}
                ref={i === messages.length - 1 ? latestMessage : undefined}
                aria-label={m.role === "user" ? "You" : "Coach"}
                className={
                  m.role === "user"
                    ? "ml-auto w-fit max-w-full whitespace-pre-wrap break-words rounded-2xl rounded-tr-sm border border-lime/25 bg-lime-soft/80 px-4 py-3 text-sm text-ink sm:max-w-lg"
                    : "max-w-3xl space-y-3 rounded-card border border-line bg-surface p-5 shadow-panel"
                }
              >
                {m.role !== "user" && (
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line/60 pb-2">
                    <span className="inline-flex items-center gap-2 font-mono text-[11px] uppercase tracking-wider text-lime">
                      <Bot size={13} aria-hidden="true" />
                      AI Coach
                    </span>
                    <Badge tone={m.comparison && !m.provider ? "cyan" : "neutral"}>
                      {m.comparison && !m.provider ? "Measured Data" : "AI-Generated Guidance"}
                    </Badge>
                  </div>
                )}

                {m.role === "user" ? (
                  m.content
                ) : (
                  <>
                    <Evidence feedback={m.feedback} />
                    <div className="text-sm leading-relaxed text-ink">
                      <Markdown text={m.content} />
                    </div>
                  </>
                )}

                {m.comparison &&
                  (sameAsBefore(messages, i) ? (
                    <details className="rounded-lg border border-line/70 bg-obsidian/40 px-3 py-2">
                      <summary className="cursor-pointer py-1 text-xs font-medium text-cyan">
                        Measured comparison (unchanged)
                      </summary>
                      <ComparisonTable result={m.comparison} name={`Joint angle comparison, message ${i + 1}`} />
                    </details>
                  ) : (
                    <section className="rounded-xl border border-line bg-obsidian/40 p-3.5">
                      <h3 className="mb-2 font-mono text-[11px] uppercase tracking-wider text-cyan">
                        Measured comparison
                      </h3>
                      <ComparisonTable result={m.comparison} name={`Joint angle comparison, message ${i + 1}`} />
                    </section>
                  ))}

                {m.feedback &&
                  Object.entries(m.feedback)
                    .filter(([k, v]) => ["positives", "improvements", "exercises", "coaching_cues", "safety_notes"].includes(k) && v.length)
                    .map(([k, v]) => (
                      <section
                        key={k}
                        className={`rounded-lg p-3 text-sm ${
                          k === "safety_notes"
                            ? "border-l-2 border-warn bg-warn/5"
                            : "border border-line/60 bg-obsidian/40"
                        }`}
                      >
                        <h3 className="mb-1.5 font-mono text-[11px] font-medium uppercase tracking-wider text-muted">
                          {k.replace(/_/g, " ")}
                        </h3>
                        <ul className="list-disc space-y-1 pl-5 text-slate-200">
                          {(v as string[]).map((t, j) => (
                            <li key={j}>
                              <Markdown inline text={t} />
                              {k !== "safety_notes" && <Origin feedback={m.feedback!} text={t} />}
                            </li>
                          ))}
                        </ul>
                      </section>
                    ))}

                <p className="pt-1 font-mono text-[11px] text-muted">
                  {new Date(m.timestamp).toLocaleString()}{" "}
                  {m.provider
                    ? `· ${m.provider} (${m.model})`
                    : m.role !== "user" && m.comparison
                      ? "· Written by the app, no AI model used"
                      : ""}
                </p>
              </article>
            ))}
          </div>

          {busy && (
            <Loading>{busy === "open" ? "Loading conversation…" : busy === "delete" ? "Deleting…" : "Coach is working…"}</Loading>
          )}
          {error && <ErrorNote>{error.text}</ErrorNote>}

          {/* Composer */}
          <form className="card space-y-3.5" aria-label="Ask the coach" onSubmit={(e) => { e.preventDefault(); send(); }}>
            <div className="flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-2 text-xs font-medium text-muted">
                Sport
                <select
                  aria-label="Sport"
                  disabled={!!id}
                  value={sport}
                  onChange={(e) => setSport(e.target.value)}
                  className="min-h-[2.35rem] capitalize"
                >
                  {["cricket", "badminton", "basketball", "tennis", "fitness", "yoga"].map((s) => (
                    <option key={s}>{s}</option>
                  ))}
                </select>
              </label>

              <fieldset className="flex min-w-0 flex-wrap gap-4">
                <legend className="sr-only">Assessment context</legend>
                {([
                  ["one", "One assessment"],
                  ["two", "Compare two"],
                ] as const).map(([v, t]) => (
                  <label key={v} className="flex min-h-[2.35rem] cursor-pointer items-center gap-2 text-xs font-medium text-ink">
                    <input
                      type="radio"
                      name="context"
                      checked={mode === v}
                      onChange={() => setMode(v)}
                      className="min-h-0 accent-lime"
                    />
                    {t}
                  </label>
                ))}
              </fieldset>
            </div>

            {id && (
              <p className="text-xs text-muted">
                The sport is fixed for a conversation. Start a new conversation to change it.
              </p>
            )}

            {mode === "one" ? (
              <div className="space-y-1.5">
                <select
                  aria-label="Assessment"
                  value={assessment}
                  onChange={(e) => setAssessment(e.target.value)}
                  className="w-full max-w-md min-h-[2.35rem]"
                >
                  <option value="">No assessment</option>
                  {options}
                </select>
                {attached && <p className="font-mono text-xs text-cyan">Attached: {label(attached)}.</p>}
              </div>
            ) : (
              <div className="space-y-2">
                <div className="flex flex-wrap gap-3">
                  <select
                    aria-label="First assessment"
                    value={first}
                    onChange={(e) => setFirst(e.target.value)}
                    className="min-h-[2.35rem] max-w-full"
                  >
                    <option value="">First assessment</option>
                    {options}
                  </select>
                  <select
                    aria-label="Second assessment"
                    value={second}
                    onChange={(e) => setSecond(e.target.value)}
                    className="min-h-[2.35rem] max-w-full"
                  >
                    <option value="">Second assessment</option>
                    {options}
                  </select>
                </div>
                <p className="text-xs text-muted">
                  {past.length < 2
                    ? "Save at least two assessments to compare them."
                    : first && first === second
                      ? "Choose two different assessments."
                      : pairReady
                        ? "The coach will use the measured comparison of these two."
                        : "Choose two assessments to enable Send."}{" "}
                  <Link className="link" to="/lab/compare">
                    Open the comparison page
                  </Link>
                </p>
              </div>
            )}

            <textarea
              ref={box}
              aria-label="Message"
              maxLength={2000}
              value={text}
              onChange={(e) => setText(e.target.value)}
              className="block w-full rounded-xl border border-line bg-obsidian px-3.5 py-3 text-sm text-ink"
              rows={3}
              placeholder="Ask about technique or training (Ctrl+Enter sends)"
              onKeyDown={(e) => {
                if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
                  e.preventDefault();
                  send();
                }
              }}
            />
            <div className="flex items-center justify-between gap-3">
              <button type="submit" disabled={!!busy || !ready} className="btn-primary">
                <Send size={15} aria-hidden="true" />
                {error?.send ? "Retry" : "Send"}
              </button>
              <span className="font-mono text-[11px] text-muted">{text.length}/2000</span>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
