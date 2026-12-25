import { useState, type FormEvent } from "react";
import { ErrorNote, PageHeader } from "../components/ui";

type Doc = { doc: string; title: string; author: string; url: string; topic: string; added: string; chunks: number; review_status?: string; reviewer?: string; reviewed_at?: string; version?: number; sport?: string; source_type?: string; published?: string; doi?: string; uploaded_at?: string; replaces?: string; root?: string };
const rootOf = (d: Doc) => d.root || d.replaces || d.doc;
const statusOf = (d: Doc) => d.review_status ?? "pending";
const FILTERS: [string, string, (d: Doc) => string][] = [
  ["status", "statuses", statusOf], ["sport", "sports", (d) => d.sport ?? ""], ["topic", "topics", (d) => d.topic],
  ["source type", "source types", (d) => d.source_type ?? ""], ["author", "authors", (d) => d.author]];
const API = "/api/v1/knowledge";

export function Knowledge() {
  const [token, setToken] = useState(""), [docs, setDocs] = useState<Doc[]>(), [query, setQuery] = useState("");
  const [note, setNote] = useState(""), [error, setError] = useState(""), [busy, setBusy] = useState(false);
  const [filters, setFilters] = useState<Record<string, string>>({}), [openId, setOpenId] = useState(""), [results, setResults] = useState<string[]>([]);

  async function call(path = "", init: RequestInit = {}) {
    const r = await fetch(API + path, { ...init, headers: { "X-Admin-Token": token, ...init.headers } });
    const body = r.status === 204 ? null : await r.json().catch(() => null);
    if (!r.ok) throw new Error(typeof body?.detail === "string" ? body.detail : `HTTP ${r.status}`);
    return body;
  }
  async function run(action?: () => Promise<string | void>) {
    setBusy(true); setError(""); setNote("");
    try { setNote((await action?.()) || ""); setDocs(await call()); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }
  function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form), files = data.getAll("file") as File[];
    run(async () => {
      setResults([]);
      let ok = 0;
      for (const [i, file] of files.entries()) {
        setNote(`Uploading ${i + 1} of ${files.length}…`);
        const body = new FormData();
        data.forEach((v, k) => { if (k !== "file") body.set(k, v); });
        body.set("file", file);
        if (files.length > 1) body.set("title", `${data.get("title")}: ${file.name}`);
        let line: string;
        try {
          const r = await call("", { method: "POST", body });
          line = r.duplicate ? "duplicate, already indexed" : `indexed ${r.chunks} chunks, awaiting review`;
          ok++;
        } catch (err) { line = `failed: ${(err as Error).message}`; }
        setResults((all) => [...all, `${file.name}: ${line}`]);
      }
      if (ok === files.length) form.reset();
      return `${ok} of ${files.length} files processed.`;
    });
  }
  function decide(d: Doc, approve: boolean) {
    const reviewer = window.prompt("Your name, for the review record");
    if (reviewer?.trim()) run(async () => { await call(`/${d.doc}/review`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ approve, reviewer }) }); });
  }
  const shown = docs?.filter((d) => FILTERS.every(([n, , get]) => !filters[n] || get(d) === filters[n]) && `${d.title} ${d.author} ${d.topic}`.toLowerCase().includes(query.toLowerCase()));
  const field = "rounded-md border border-line bg-transparent px-3 py-2";

  const open = docs?.find((d) => d.doc === openId);
  const actions = (d: Doc) => <div className="mt-2 flex flex-wrap gap-2">
    <button className="btn-secondary" disabled={busy} onClick={() => decide(d, true)}>Approve</button>
    <button className="btn-secondary" disabled={busy} onClick={() => decide(d, false)}>Reject</button>
    <button className="btn-secondary" disabled={busy} onClick={() => window.confirm(`Delete "${d.title}" version ${d.version ?? 1}?`) && run(async () => { await call(`/${d.doc}`, { method: "DELETE" }); return "Deleted."; })}>Delete</button>
  </div>;

  return (
    <div className="space-y-6">
      <PageHeader title="Knowledge Base">Only approved sources are used by the AI Coach.</PageHeader>
      <form className="flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); run(); }}>
        <input type="password" aria-label="Admin token" placeholder="Admin token" className={field} value={token} onChange={(e) => { setToken(e.target.value); setDocs(undefined); }} />
        <button className="btn-primary" disabled={busy || !token}>Load sources</button>
      </form>
      {error && <ErrorNote>{error}</ErrorNote>}
      <p role="status">{busy ? "Working…" : note}</p>
      {docs && open && <section aria-label="Document details" className="space-y-4">
        <button className="btn-secondary" onClick={() => setOpenId("")}>Back to list</button>
        <h2>{open.title}</h2>
        <dl className="grid gap-x-4 gap-y-1 break-words sm:grid-cols-[max-content_1fr]">{Object.entries({
          Author: open.author, "Publication date": open.published, DOI: open.doi, "Source URL": open.url, Sport: open.sport, Topic: open.topic,
          "Source type": open.source_type, Status: statusOf(open), Reviewer: open.reviewer, Reviewed: open.reviewed_at, Uploaded: open.uploaded_at ?? open.added,
          Chunks: open.chunks, Version: open.version ?? 1, "Document ID": open.doc,
        }).map(([k, v]) => <div key={k} className="contents"><dt className="text-slate-400">{k}</dt><dd>{v || "Not recorded"}</dd></div>)}</dl>
        {actions(open)}
        <h3>Version history</h3>
        <ul className="space-y-1">{docs.filter((d) => rootOf(d) === rootOf(open)).sort((a, b) => (b.version ?? 1) - (a.version ?? 1)).map((d) => <li key={d.doc}>
          <button className="underline" aria-current={d.doc === open.doc} onClick={() => setOpenId(d.doc)}>Version {d.version ?? 1}</button>: {statusOf(d) === "approved" ? "approved (active)" : statusOf(d)}
        </li>)}</ul>
      </section>}
      {docs && !open && <>
        <p>{docs.length} documents · {docs.reduce((n, d) => n + d.chunks, 0)} chunks · {docs.filter((d) => d.review_status === "approved").length} approved</p>
        <form className="flex flex-wrap gap-2" onSubmit={upload}>
          <input type="file" name="file" accept=".pdf,.txt,.md,.html,.htm" multiple required aria-label="Source files" />
          {["title", "author", "url", "topic"].map((n) => <input key={n} name={n} required aria-label={n} placeholder={n === "url" ? "DOI or URL" : n} className={field} />)}
          {["sport", "source_type", "published", "doi"].map((n) => <input key={n} name={n} aria-label={n} placeholder={`${n.replace("_", " ")} (optional)`} className={field} />)}
          <input name="replaces" aria-label="Replaces document ID" placeholder="Replaces ID (optional, one file)" className={field} />
          <button className="btn-secondary" disabled={busy}>Upload</button>
        </form>
        {results.length > 0 && <ul aria-label="Upload results">{results.map((r, i) => <li key={i}>{r}</li>)}</ul>}
        <div className="flex flex-wrap gap-2">{FILTERS.map(([n, plural, get]) =>
          <select key={n} aria-label={`Filter by ${n}`} className={field} value={filters[n] ?? ""} onChange={(e) => setFilters({ ...filters, [n]: e.target.value })}>
            <option value="">All {plural}</option>
            {[...new Set(docs.map(get).filter(Boolean))].sort().map((v) => <option key={v} value={v}>{v}</option>)}
          </select>)}</div>
        <input aria-label="Search sources" placeholder="Search title, author or topic" className={`${field} w-full`} value={query} onChange={(e) => setQuery(e.target.value)} />
        {!shown?.length && <p>No sources to show.</p>}
        <ul className="space-y-3">{shown?.map((d) => <li key={d.doc} className="rounded-md border border-line p-4">
          <h2><button className="underline" onClick={() => setOpenId(d.doc)}>{d.title}</button></h2>
          <p className="break-words text-slate-300">{d.author} · {d.url} · {d.topic} · added {d.added} · {d.chunks} chunks · version {d.version ?? 1} · ID {d.doc}</p>
          <p>{d.review_status ?? "pending"}{d.reviewer && ` by ${d.reviewer}`}{d.reviewed_at && ` on ${d.reviewed_at.slice(0, 10)}`}</p>
          {actions(d)}
        </li>)}</ul>
      </>}
    </div>
  );
}
