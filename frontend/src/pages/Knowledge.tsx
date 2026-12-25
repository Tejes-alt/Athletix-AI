import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import {
  CheckCircle2,
  Database,
  FileText,
  Layers,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldAlert,
  Sparkles,
  Trash2,
  Upload,
  XCircle,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { AuthGate, Badge, Empty, ErrorNote, Loading, PageHeader, ProgressBar, Tabs } from "../components/ui";

type Doc = {
  doc: string;
  job_id?: string;
  filename?: string;
  title: string;
  author: string;
  url: string;
  topic: string;
  added: string;
  chunks: number;
  review_status?: string;
  verified?: boolean;
  reviewer?: string;
  reviewed_at?: string;
  ingestion_status?: string;
  stage?: string;
  progress?: number;
  error_category?: string | null;
  error_message?: string | null;
  version?: number;
  sport?: string;
  source_type?: string;
  published?: string;
  doi?: string;
  uploaded_at?: string;
  replaces?: string;
  root?: string;
};

type Job = {
  id: string;
  doc?: string;
  job_id?: string;
  filename: string;
  status: string;
  stage?: string;
  progress?: number;
  chunks?: number;
  total_chunks?: number;
  processed_chunks?: number;
  expected_chunks?: number;
  retries?: number;
  max_retries?: number;
  error_category?: string | null;
  error_message?: string | null;
  uploaded_at?: string;
  completed_at?: string | null;
  duration_ms?: number | null;
  embedding_model?: string;
  meta?: { title?: string };
};

type Stats = {
  embedding_model: string;
  collection_name: string;
  chroma_status: string;
  total_documents: number;
  total_chunks: number;
  approved_documents: number;
  pending_documents: number;
  rejected_documents: number;
  superseded_documents: number;
  sports_count: number;
  topics_count: number;
  queue: Record<string, number>;
};

type ChunkItem = {
  chunk_id: string;
  index: number;
  page: number;
  text: string;
  verified: boolean;
  review_status: string;
  char_count: number;
};

type SearchResult = {
  id: string;
  chunk_id: string;
  doc: string;
  title: string;
  author: string;
  topic: string;
  sport: string;
  source_type: string;
  published: string;
  doi: string;
  url: string;
  page: number;
  verified: boolean;
  review_status: string;
  distance: number;
  similarity: number;
  within_coach_threshold: boolean;
  text: string;
  reference: string;
};

type TabId = "sources" | "upload" | "jobs" | "search";

const rootOf = (d: Doc) => d.root || d.replaces || d.doc;
const statusOf = (d: Doc) => d.review_status ?? "pending";
const isActiveJob = (j: Job) => j.status === "queued" || j.status === "processing";
const PAGE_SIZE = 10;
const FILTERS: [string, string, (d: Doc) => string][] = [
  ["status", "statuses", statusOf],
  ["sport", "sports", (d) => d.sport ?? ""],
  ["topic", "topics", (d) => d.topic],
  ["source type", "source types", (d) => d.source_type ?? ""],
  ["author", "authors", (d) => d.author],
];
const API = "/api/v1/knowledge";

function statusTone(status: string): "lime" | "cyan" | "warn" | "danger" | "neutral" {
  switch (status) {
    case "approved":
    case "completed":
      return "lime";
    case "processing":
    case "queued":
      return "cyan";
    case "pending":
    case "superseded":
      return "warn";
    case "rejected":
    case "failed":
      return "danger";
    default:
      return "neutral";
  }
}

export function Knowledge() {
  const { authFetch, user, loading: authLoading } = useAuth();
  const isAdmin = user?.role === "admin";

  const [tab, setTab] = useState<TabId>("sources");
  const [docs, setDocs] = useState<Doc[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [stats, setStats] = useState<Stats | null>(null);
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const [filters, setFilters] = useState<Record<string, string>>({});

  const [openId, setOpenId] = useState("");
  const [editing, setEditing] = useState(false);
  const [chunks, setChunks] = useState<ChunkItem[]>([]);
  const [chunksTotal, setChunksTotal] = useState(0);
  const [chunksLoading, setChunksLoading] = useState(false);
  const [chunksError, setChunksError] = useState("");

  const [results, setResults] = useState<string[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchCount, setSearchCount] = useState(6);
  const [includeUnverified, setIncludeUnverified] = useState(false);
  const [searchResults, setSearchResults] = useState<SearchResult[] | null>(null);
  const [searchMeta, setSearchMeta] = useState<{ model: string; maxDist: number } | null>(null);
  const [searchBusy, setSearchBusy] = useState(false);

  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");

  const call = useCallback(
    async (path = "", init: RequestInit = {}) => {
      const r = await authFetch(API + path, init);
      const body = r.status === 204 ? null : await r.json().catch(() => null);
      if (!r.ok) {
        throw new Error(typeof body?.detail === "string" ? body.detail : `HTTP ${r.status}`);
      }
      return body;
    },
    [authFetch],
  );

  const refreshAll = useCallback(async () => {
    const [d, j, st] = await Promise.all([
      call("?include_jobs=true"),
      call("/ingestions").catch(() => [] as Job[]),
      call("/stats").catch(() => null as Stats | null),
    ]);
    setDocs(Array.isArray(d) ? d : Array.isArray(d?.items) ? d.items : []);
    if (Array.isArray(j)) setJobs(j);
    if (st) setStats(st);
  }, [call]);

  useEffect(() => {
    if (authLoading) return;
    if (!isAdmin) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    refreshAll()
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Failed to load Knowledge Base"))
      .finally(() => setLoading(false));
  }, [authLoading, isAdmin, refreshAll]);

  const hasActiveJobs = jobs.some(isActiveJob);
  useEffect(() => {
    if (!isAdmin || !hasActiveJobs) return;
    const timer = window.setInterval(async () => {
      try {
        const nextJobs = await call("/ingestions");
        if (Array.isArray(nextJobs)) {
          const stillActive = nextJobs.some(isActiveJob);
          setJobs(nextJobs);
          if (!stillActive) {
            await refreshAll();
          }
        }
      } catch {
        // Next poll tick retries while active jobs exist.
      }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [isAdmin, hasActiveJobs, call, refreshAll]);

  // Load real indexed chunks whenever a document preview is opened
  useEffect(() => {
    if (!openId || !isAdmin) {
      setChunks([]);
      setChunksTotal(0);
      setChunksError("");
      return;
    }
    let cancelled = false;
    setChunksLoading(true);
    setChunksError("");
    call(`/${encodeURIComponent(openId)}/chunks?limit=50`)
      .then((res) => {
        if (cancelled) return;
        setChunks(Array.isArray(res?.items) ? res.items : []);
        setChunksTotal(typeof res?.total === "number" ? res.total : 0);
      })
      .catch((e: unknown) => {
        if (cancelled) return;
        setChunks([]);
        setChunksTotal(0);
        setChunksError(e instanceof Error ? e.message : "Could not load chunk previews.");
      })
      .finally(() => {
        if (!cancelled) setChunksLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [openId, isAdmin, call]);

  async function run(action?: () => Promise<string | void>) {
    setBusy(true);
    setError("");
    setNote("");
    try {
      const message = await action?.();
      if (message) setNote(message);
      await refreshAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Operation failed");
    } finally {
      setBusy(false);
    }
  }

  function upload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form);
    const files = data.getAll("file") as File[];
    run(async () => {
      setResults([]);
      let ok = 0;
      for (const [i, file] of files.entries()) {
        setNote(`Uploading ${i + 1} of ${files.length}…`);
        const body = new FormData();
        data.forEach((v, k) => {
          if (k !== "file") body.set(k, v);
        });
        body.set("file", file);
        if (files.length > 1) body.set("title", `${data.get("title")}: ${file.name}`);
        let line: string;
        try {
          const r = await call("", { method: "POST", body });
          if (r.duplicate) {
            line = "duplicate — already submitted";
          } else if (r.status === "queued") {
            line = `queued for background ingestion (job ${r.job_id?.slice(0, 8) ?? r.doc})`;
          } else {
            line = `indexed ${r.chunks} chunks, awaiting review`;
          }
          ok++;
        } catch (err) {
          line = `failed: ${err instanceof Error ? err.message : "upload error"}`;
        }
        setResults((all) => [...all, `${file.name}: ${line}`]);
      }
      if (ok === files.length) form.reset();
      if (ok > 0) setTab("jobs");
      return `${ok} of ${files.length} file(s) submitted.`;
    });
  }

  function decide(d: Doc, approve: boolean) {
    run(async () => {
      const r = await call(`/${encodeURIComponent(d.doc)}/review`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ approve }),
      });
      return approve ? `Approved by ${r.reviewer ?? user?.email}.` : `Rejected by ${r.reviewer ?? user?.email}.`;
    });
  }

  function reprocess(d: Doc) {
    if (!window.confirm(`Reprocess "${d.title}"? Existing chunks will be cleared and re-indexed; approval will reset to pending.`)) return;
    run(async () => {
      await call(`/${encodeURIComponent(d.doc)}/reprocess`, { method: "POST" });
      return "Document queued for reprocessing.";
    });
  }

  function retryJob(j: Job) {
    run(async () => {
      await call(`/ingestions/${encodeURIComponent(j.doc ?? j.id)}/retry`, { method: "POST" });
      return "Retry queued.";
    });
  }

  function saveMetadata(e: FormEvent<HTMLFormElement>, d: Doc) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const payload: Record<string, string> = {};
    ["title", "author", "url", "topic", "sport", "source_type", "published", "doi"].forEach((k) => {
      payload[k] = String(form.get(k) ?? "").trim();
    });
    run(async () => {
      await call(`/${encodeURIComponent(d.doc)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      setEditing(false);
      return "Metadata updated.";
    });
  }

  async function runSemanticSearch(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (searchQuery.trim().length < 2) {
      setError("Enter at least 2 characters to run semantic search.");
      return;
    }
    setSearchBusy(true);
    setError("");
    try {
      const qs = new URLSearchParams({
        q: searchQuery.trim(),
        n_results: String(searchCount),
        include_unverified: String(includeUnverified),
      });
      const res = await call(`/search?${qs.toString()}`);
      setSearchResults(Array.isArray(res?.results) ? res.results : []);
      setSearchMeta({
        model: res?.embedding_model || "",
        maxDist: typeof res?.max_distance_threshold === "number" ? res.max_distance_threshold : 0.6,
      });
    } catch (err) {
      setSearchResults(null);
      setError(err instanceof Error ? err.message : "Semantic search failed");
    } finally {
      setSearchBusy(false);
    }
  }

  if (authLoading || loading) {
    return <Loading>Loading Knowledge Base…</Loading>;
  }

  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Scientific RAG" title="Knowledge Base">
          Upload, verify, index, and test sports-science sources powering AI Coach citations.
        </PageHeader>
        <AuthGate
          title="Administrator sign-in required"
          description="Knowledge Base ingestion, approval workflows, ChromaDB indexing, and retrieval testing are protected by role-based access control."
        />
      </div>
    );
  }

  if (!isAdmin) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Scientific RAG" title="Knowledge Base">
          Curated, verified sports-science sources indexed in ChromaDB for evidence-aware AI coaching.
        </PageHeader>
        <section className="card flex flex-col items-start gap-3 border-warn/30">
          <div className="flex items-center gap-2 text-warn">
            <ShieldAlert size={18} aria-hidden="true" />
            <h2 className="font-display text-lg font-semibold">Administrator role required</h2>
          </div>
          <p className="text-sm text-muted">
            Your account ({user.email}) has the <span className="font-mono text-ink">{user.role}</span> role. Only administrators can upload, approve, reprocess, or delete shared Knowledge Base sources. You can still use approved sources automatically inside AI Coach.
          </p>
          <Link to="/coach" className="btn-primary">
            <Sparkles size={15} aria-hidden="true" />
            Open AI Coach
          </Link>
        </section>
      </div>
    );
  }

  const jobByDoc = new Map(jobs.map((j) => [j.doc ?? j.id, j]));
  const shown = docs.filter(
    (d) =>
      FILTERS.every(([n, , get]) => !filters[n] || get(d) === filters[n]) &&
      `${d.title} ${d.author} ${d.topic} ${d.doi ?? ""} ${d.filename ?? ""}`.toLowerCase().includes(query.toLowerCase()),
  );
  const totalPages = Math.max(1, Math.ceil(shown.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages - 1);
  const paged = shown.slice(safePage * PAGE_SIZE, (safePage + 1) * PAGE_SIZE);
  const open = docs.find((d) => d.doc === openId);

  const actions = (d: Doc) => {
    const job = jobByDoc.get(d.doc);
    const active = job ? isActiveJob(job) : false;
    const blocked = busy || active;
    const failed = job?.status === "failed";
    return (
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className="btn-secondary min-h-[2rem] px-3 text-xs text-lime border-lime/30 hover:border-lime"
          disabled={blocked || failed}
          onClick={() => decide(d, true)}
        >
          <CheckCircle2 size={13} aria-hidden="true" />
          Approve
        </button>
        <button
          type="button"
          className="btn-secondary min-h-[2rem] px-3 text-xs"
          disabled={blocked}
          onClick={() => decide(d, false)}
        >
          <XCircle size={13} aria-hidden="true" />
          Reject
        </button>
        <button
          type="button"
          className="btn-secondary min-h-[2rem] px-3 text-xs"
          disabled={blocked}
          onClick={() => reprocess(d)}
        >
          <RotateCcw size={13} aria-hidden="true" />
          Reprocess
        </button>
        <button
          type="button"
          className="btn-secondary min-h-[2rem] px-3 text-xs text-danger hover:border-danger/50"
          disabled={blocked}
          onClick={() =>
            window.confirm(`Delete "${d.title}" version ${d.version ?? 1}?`) &&
            run(async () => {
              await call(`/${encodeURIComponent(d.doc)}`, { method: "DELETE" });
              if (openId === d.doc) setOpenId("");
              return "Document deleted.";
            })
          }
        >
          <Trash2 size={13} aria-hidden="true" />
          Delete
        </button>
      </div>
    );
  };

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Scientific RAG"
        title="Knowledge Base"
        actions={
          <>
            <button type="button" className="btn-secondary text-xs" disabled={busy} onClick={() => run()}>
              <RefreshCw size={14} aria-hidden="true" />
              Refresh
            </button>
            <Link to="/coach" className="btn-primary text-xs">
              <Sparkles size={14} aria-hidden="true" />
              Test in AI Coach
            </Link>
          </>
        }
      >
        Manage verified sports-science literature indexed in ChromaDB. Only fully ingested and approved sources are retrieved and cited by AI Coach.
      </PageHeader>

      {error && <ErrorNote>{error}</ErrorNote>}
      {(busy || hasActiveJobs || note) && (
        <p role="status" className="rounded-card border border-line bg-surface px-4 py-2.5 text-sm text-muted">
          {busy ? "Working…" : hasActiveJobs ? "Background ingestion in progress (auto-refreshing)…" : note}
        </p>
      )}

      {/* Real RAG Statistics Strip */}
      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5" aria-label="Knowledge Base statistics">
        <div className="card p-4">
          <p className="font-mono text-[10px] uppercase tracking-wider text-muted">Documents</p>
          <p className="mt-1 font-display text-2xl font-semibold text-ink tabular-nums">
            {stats?.total_documents ?? docs.length}
          </p>
        </div>
        <div className="card p-4">
          <p className="font-mono text-[10px] uppercase tracking-wider text-lime">Approved (Live)</p>
          <p className="mt-1 font-display text-2xl font-semibold text-lime tabular-nums">
            {stats?.approved_documents ?? docs.filter((d) => statusOf(d) === "approved").length}
          </p>
        </div>
        <div className="card p-4">
          <p className="font-mono text-[10px] uppercase tracking-wider text-warn">Pending Review</p>
          <p className="mt-1 font-display text-2xl font-semibold text-warn tabular-nums">
            {stats?.pending_documents ?? docs.filter((d) => statusOf(d) === "pending").length}
          </p>
        </div>
        <div className="card p-4">
          <p className="font-mono text-[10px] uppercase tracking-wider text-cyan">Indexed Chunks</p>
          <p className="mt-1 font-display text-2xl font-semibold text-cyan tabular-nums">
            {stats?.total_chunks ?? docs.reduce((n, d) => n + d.chunks, 0)}
          </p>
        </div>
        <div className="card p-4">
          <p className="font-mono text-[10px] uppercase tracking-wider text-muted flex items-center gap-1">
            <Database size={11} aria-hidden="true" />
            Embedding Model
          </p>
          <p className="mt-1 truncate font-mono text-xs text-ink" title={stats?.embedding_model ?? ""}>
            {stats?.embedding_model || "—"}
          </p>
          <p className="mt-0.5 font-mono text-[10px] text-muted">
            ChromaDB: {stats?.chroma_status === "ok" ? "connected" : stats?.chroma_status || "checking"}
          </p>
        </div>
      </section>

      {open ? (
        <section aria-label="Document details" className="card space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn-secondary text-xs" onClick={() => { setOpenId(""); setEditing(false); }}>
                Back to sources
              </button>
              <button type="button" className="btn-secondary text-xs" onClick={() => setEditing((v) => !v)}>
                {editing ? "Cancel edit" : "Edit metadata"}
              </button>
            </div>
            <Badge tone={statusTone(statusOf(open))}>{statusOf(open)}</Badge>
          </div>

          <div>
            <h2 className="font-display text-2xl font-semibold text-ink">{open.title}</h2>
            <p className="mt-1 text-xs text-muted font-mono">ID: {open.doc} · v{open.version ?? 1} · {open.chunks} chunks</p>
          </div>

          {editing ? (
            <form className="grid gap-3 rounded-xl border border-line bg-obsidian/50 p-4 sm:grid-cols-2" onSubmit={(e) => saveMetadata(e, open)}>
              {(["title", "author", "url", "topic", "sport", "source_type", "published", "doi"] as const).map((k) => (
                <label key={k} className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted">
                  <span>{k.replace("_", " ")}</span>
                  <input
                    name={k}
                    defaultValue={open[k] ?? ""}
                    required={["title", "author", "url", "topic"].includes(k)}
                    className="obs-input normal-case text-sm text-ink"
                  />
                </label>
              ))}
              <div className="sm:col-span-2 flex gap-2 pt-2">
                <button type="submit" className="btn-primary text-xs" disabled={busy}>Save metadata</button>
                <button type="button" className="btn-secondary text-xs" onClick={() => setEditing(false)}>Cancel</button>
              </div>
            </form>
          ) : (
            <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2 lg:grid-cols-3 rounded-xl border border-line bg-obsidian/40 p-4">
              {Object.entries({
                Author: open.author,
                "Publication date": open.published,
                DOI: open.doi,
                "Source URL": open.url,
                Sport: open.sport,
                Topic: open.topic,
                "Source type": open.source_type,
                Reviewer: open.reviewer,
                Reviewed: open.reviewed_at ? open.reviewed_at.slice(0, 10) : "",
                Uploaded: open.uploaded_at ?? open.added,
              }).map(([k, v]) => (
                <div key={k} className="min-w-0">
                  <dt className="font-mono text-[10px] uppercase tracking-wider text-muted">{k}</dt>
                  <dd className="break-words text-ink">{v || "Not recorded"}</dd>
                </div>
              ))}
            </dl>
          )}

          {actions(open)}

          {/* Version History */}
          <div className="space-y-2">
            <h3 className="font-display text-base font-semibold">Version History</h3>
            <ul className="flex flex-wrap gap-2">
              {docs
                .filter((d) => rootOf(d) === rootOf(open))
                .sort((a, b) => (b.version ?? 1) - (a.version ?? 1))
                .map((d) => (
                  <li key={d.doc}>
                    <button
                      type="button"
                      onClick={() => setOpenId(d.doc)}
                      className={`rounded-lg border px-3 py-1.5 text-xs font-mono transition-colors ${
                        d.doc === open.doc ? "border-lime/50 bg-lime-soft/50 text-lime" : "border-line bg-obsidian/50 text-muted hover:text-ink"
                      }`}
                    >
                      v{d.version ?? 1} · {statusOf(d)}
                    </button>
                  </li>
                ))}
            </ul>
          </div>

          {/* Real Indexed Chunks Preview */}
          <div className="space-y-3 border-t border-line/70 pt-4">
            <div className="flex items-center justify-between gap-2">
              <h3 className="flex items-center gap-2 font-display text-base font-semibold">
                <Layers size={15} className="text-cyan" aria-hidden="true" />
                Indexed Chunks Preview ({chunksTotal})
              </h3>
              {chunksTotal > chunks.length && (
                <span className="text-xs text-muted">Showing first {chunks.length} of {chunksTotal}</span>
              )}
            </div>
            {chunksLoading ? (
              <p className="text-sm text-muted">Loading indexed chunks from ChromaDB…</p>
            ) : chunksError ? (
              <ErrorNote>{chunksError}</ErrorNote>
            ) : chunks.length === 0 ? (
              <Empty>No indexed chunks available for preview yet.</Empty>
            ) : (
              <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1">
                {chunks.map((c) => (
                  <div key={c.chunk_id} className="rounded-xl border border-line bg-obsidian/60 p-3 text-xs space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[10.5px] text-muted">
                      <span>Chunk #{c.index + 1}{c.page ? ` · p. ${c.page}` : ""} · {c.char_count} chars</span>
                      <Badge tone={c.verified ? "lime" : "warn"}>{c.review_status}</Badge>
                    </div>
                    <p className="leading-relaxed text-slate-200 whitespace-pre-wrap">{c.text}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>
      ) : (
        <Tabs<TabId>
          label="Knowledge Base sections"
          tabs={[
            ["sources", `Sources (${docs.length})`],
            ["upload", "Upload Documents"],
            ["jobs", `Ingestion Jobs (${jobs.length})`],
            ["search", "Semantic Search & Test"],
          ]}
          value={tab}
          onChange={setTab}
        >
          {tab === "sources" && (
            <div className="space-y-4">
              <div className="card space-y-3">
                <input
                  aria-label="Search sources"
                  placeholder="Search title, author, topic, DOI, or filename…"
                  className="obs-input w-full"
                  value={query}
                  onChange={(e) => {
                    setQuery(e.target.value);
                    setPage(0);
                  }}
                />
                <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
                  {FILTERS.map(([n, plural, get]) => (
                    <select
                      key={n}
                      aria-label={`Filter by ${n}`}
                      className="obs-input text-xs"
                      value={filters[n] ?? ""}
                      onChange={(e) => {
                        setFilters({ ...filters, [n]: e.target.value });
                        setPage(0);
                      }}
                    >
                      <option value="">All {plural}</option>
                      {[...new Set(docs.map(get).filter(Boolean))].sort().map((v) => (
                        <option key={v} value={v}>{v}</option>
                      ))}
                    </select>
                  ))}
                </div>
              </div>

              {!shown.length ? (
                <Empty icon={FileText} title="No sources match your filters">
                  Upload a PDF, DOCX, TXT, Markdown, or HTML file in the Upload tab to build your sports-science Knowledge Base.
                </Empty>
              ) : (
                <ul className="space-y-3">
                  {paged.map((d) => (
                    <li key={d.doc} className="card space-y-3">
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0 space-y-1">
                          <h2 className="font-display text-lg font-semibold">
                            <button type="button" className="text-left text-ink hover:text-lime transition-colors" onClick={() => setOpenId(d.doc)}>
                              {d.title}
                            </button>
                          </h2>
                          <p className="break-words text-xs text-muted">
                            {d.author || "Unknown author"} · {d.topic || "No topic"}
                            {d.sport ? ` · ${d.sport}` : ""}
                            {d.published ? ` · ${d.published}` : ""}
                            {d.doi ? ` · DOI: ${d.doi}` : ""}
                          </p>
                          <p className="font-mono text-[11px] text-muted">
                            {d.chunks} chunks · v{d.version ?? 1} · added {d.added} · ID {d.doc}
                            {d.reviewer ? ` · reviewed by ${d.reviewer}` : ""}
                          </p>
                        </div>
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge tone={statusTone(statusOf(d))}>{statusOf(d)}</Badge>
                          {d.ingestion_status && d.ingestion_status !== "completed" && (
                            <Badge tone={statusTone(d.ingestion_status)}>{d.ingestion_status}</Badge>
                          )}
                        </div>
                      </div>
                      {d.error_message && (
                        <p className="rounded-lg border border-warn/30 bg-warn/10 px-3 py-1.5 text-xs text-amber-200">
                          {d.error_category ? `[${d.error_category}] ` : ""}{d.error_message}
                        </p>
                      )}
                      <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-line/60">
                        <button type="button" className="text-xs font-mono text-cyan hover:underline" onClick={() => setOpenId(d.doc)}>
                          Preview metadata &amp; chunks →
                        </button>
                        {actions(d)}
                      </div>
                    </li>
                  ))}
                </ul>
              )}

              {shown.length > PAGE_SIZE && (
                <nav aria-label="Knowledge base pages" className="flex items-center justify-center gap-4">
                  <button type="button" className="btn-secondary text-xs" disabled={safePage === 0} onClick={() => setPage(safePage - 1)}>
                    Previous
                  </button>
                  <span role="status" className="font-mono text-xs text-muted">
                    Page {safePage + 1} of {totalPages}
                  </span>
                  <button type="button" className="btn-secondary text-xs" disabled={safePage + 1 >= totalPages} onClick={() => setPage(safePage + 1)}>
                    Next
                  </button>
                </nav>
              )}
            </div>
          )}

          {tab === "upload" && (
            <form className="card space-y-4" onSubmit={upload}>
              <div>
                <h2 className="font-display text-lg font-semibold">Upload Scientific Documents</h2>
                <p className="text-xs text-muted">
                  Supports PDF, DOCX, TXT, Markdown, and HTML. Files are validated, extracted, chunked, embedded, and indexed in ChromaDB by the background worker, then queued for administrator approval.
                </p>
              </div>
              <label className="flex flex-col items-center justify-center gap-2 rounded-card border-2 border-dashed border-line bg-obsidian/50 p-6 text-center cursor-pointer hover:border-lime/50">
                <Upload size={22} className="text-lime" aria-hidden="true" />
                <span className="text-sm font-medium text-ink">Select one or more PDF, DOCX, TXT, MD, or HTML files</span>
                <input type="file" name="file" accept=".pdf,.txt,.docx,.md,.html,.htm" multiple required aria-label="Source files" className="text-xs text-muted" />
              </label>

              <div className="grid gap-3 sm:grid-cols-2">
                {["title", "author", "url", "topic"].map((n) => (
                  <label key={n} className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted">
                    <span>{n === "url" ? "Source URL or DOI *" : `${n} *`}</span>
                    <input
                      name={n}
                      required
                      aria-label={n}
                      placeholder={n === "url" ? "https://... or 10.1234/..." : n}
                      className="obs-input normal-case text-sm text-ink"
                    />
                  </label>
                ))}
                {["sport", "source_type", "published", "doi"].map((n) => (
                  <label key={n} className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted">
                    <span>{n.replace("_", " ")}</span>
                    <input
                      name={n}
                      aria-label={n}
                      placeholder="Optional"
                      className="obs-input normal-case text-sm text-ink"
                    />
                  </label>
                ))}
                <label className="flex flex-col gap-1 font-mono text-[11px] uppercase tracking-wider text-muted sm:col-span-2">
                  <span>Replaces document ID (optional, single file version bump)</span>
                  <input name="replaces" aria-label="Replaces document ID" placeholder="Existing doc ID to create a new version" className="obs-input normal-case text-sm text-ink" />
                </label>
              </div>

              <button type="submit" className="btn-primary" disabled={busy}>
                <Upload size={15} aria-hidden="true" />
                {busy ? "Submitting…" : "Upload & Queue Ingestion"}
              </button>

              {results.length > 0 && (
                <ul aria-label="Upload results" className="space-y-1 rounded-xl border border-line bg-obsidian/60 p-3 font-mono text-xs text-slate-200">
                  {results.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              )}
            </form>
          )}

          {tab === "jobs" && (
            <section aria-label="Ingestion jobs" className="card space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h2 className="font-display text-lg font-semibold">Ingestion Queue ({jobs.length})</h2>
                <button type="button" className="btn-secondary text-xs" disabled={busy} onClick={() => run()}>
                  <RefreshCw size={13} aria-hidden="true" />
                  Refresh
                </button>
              </div>
              {jobs.length === 0 ? (
                <Empty>No ingestion jobs recorded yet.</Empty>
              ) : (
                <ul className="space-y-2.5">
                  {jobs.slice(0, 30).map((j) => {
                    const pct = Math.max(0, Math.min(100, j.progress ?? (j.status === "completed" ? 100 : 0)));
                    const totalChunks = j.total_chunks ?? j.expected_chunks ?? j.chunks ?? 0;
                    const doneChunks = j.processed_chunks ?? (j.status === "completed" ? totalChunks : 0);
                    return (
                      <li key={j.id} className="rounded-xl border border-line bg-obsidian/60 p-3.5 text-sm space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-medium text-ink">{j.meta?.title || j.filename}</span>
                          <Badge tone={statusTone(j.status)}>
                            {j.status}{j.stage && j.stage !== j.status ? ` · ${j.stage.replace(/_/g, " ")}` : ""}
                          </Badge>
                        </div>
                        {(j.status === "queued" || j.status === "processing") && (
                          <ProgressBar value={pct} tone="cyan" label="Ingestion progress" />
                        )}
                        <p className="font-mono text-[11px] text-muted">
                          {j.filename} · {doneChunks}/{totalChunks || "?"} chunks · {pct}%
                          {j.retries ? ` · retries: ${j.retries}` : ""}
                          {j.duration_ms != null ? ` · ${j.duration_ms} ms` : ""}
                          {j.job_id ? ` · job ${j.job_id.slice(0, 8)}` : ""}
                        </p>
                        {j.error_message && (
                          <p className="text-xs text-amber-200">
                            {j.error_category ? `[${j.error_category}] ` : ""}{j.error_message}
                          </p>
                        )}
                        {j.status === "failed" && (j.retries ?? 0) < (j.max_retries ?? 3) && (
                          <button type="button" className="btn-secondary text-xs min-h-[1.9rem] px-3" disabled={busy} onClick={() => retryJob(j)}>
                            <RotateCcw size={12} aria-hidden="true" />
                            Retry ingestion
                          </button>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
            </section>
          )}

          {tab === "search" && (
            <div className="space-y-4">
              <form className="card space-y-3" onSubmit={runSemanticSearch}>
                <div>
                  <h2 className="flex items-center gap-2 font-display text-lg font-semibold">
                    <Search size={16} className="text-cyan" aria-hidden="true" />
                    Semantic Search &amp; Retrieval Test
                  </h2>
                  <p className="text-xs text-muted">
                    Query ChromaDB using the live embedding model to inspect exactly what passages and citation references AI Coach receives.
                  </p>
                </div>
                <div className="flex flex-wrap gap-2">
                  <input
                    type="text"
                    placeholder="e.g., optimal squat depth knee torque biomechanics"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className="obs-input flex-1 min-w-[240px]"
                  />
                  <select
                    aria-label="Number of results"
                    value={searchCount}
                    onChange={(e) => setSearchCount(Number(e.target.value))}
                    className="obs-input w-24 text-xs"
                  >
                    <option value={3}>Top 3</option>
                    <option value={6}>Top 6</option>
                    <option value={10}>Top 10</option>
                    <option value={15}>Top 15</option>
                  </select>
                  <button type="submit" disabled={searchBusy} className="btn-primary">
                    <Search size={14} aria-hidden="true" />
                    {searchBusy ? "Searching…" : "Run Retrieval"}
                  </button>
                </div>
                <label className="flex items-center gap-2 text-xs text-muted cursor-pointer w-fit">
                  <input
                    type="checkbox"
                    checked={includeUnverified}
                    onChange={(e) => setIncludeUnverified(e.target.checked)}
                    className="accent-lime"
                  />
                  Include pending / unverified chunks (preview mode; AI Coach only uses approved sources)
                </label>
              </form>

              {searchResults !== null && (
                <section className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted font-mono">
                    <span>{searchResults.length} passage(s) retrieved</span>
                    {searchMeta && (
                      <span>Model: {searchMeta.model} · Coach max distance: {searchMeta.maxDist}</span>
                    )}
                  </div>
                  {searchResults.length === 0 ? (
                    <Empty>No matching passages found in ChromaDB. Ensure documents are indexed and approved.</Empty>
                  ) : (
                    <div className="space-y-3">
                      {searchResults.map((r) => (
                        <article key={r.chunk_id} className="card space-y-2.5 text-sm">
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div className="min-w-0">
                              <p className="font-mono text-xs text-lime">{r.reference}</p>
                              <p className="mt-0.5 text-xs text-muted">
                                {r.topic}{r.sport ? ` · ${r.sport}` : ""}{r.published ? ` · ${r.published}` : ""}
                              </p>
                            </div>
                            <div className="flex flex-wrap items-center gap-2">
                              <Badge tone={r.within_coach_threshold ? "lime" : "neutral"}>
                                {(r.similarity * 100).toFixed(1)}% sim (d={r.distance.toFixed(3)})
                              </Badge>
                              <Badge tone={r.verified ? "cyan" : "warn"}>
                                {r.verified ? "approved" : r.review_status}
                              </Badge>
                            </div>
                          </div>
                          <p className="rounded-lg border border-line bg-obsidian/60 p-3 text-xs leading-relaxed text-slate-200 whitespace-pre-wrap">
                            {r.text}
                          </p>
                          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-muted">
                            <span>{r.within_coach_threshold ? "Eligible for AI Coach citation" : "Above distance threshold — filtered out by AI Coach"}</span>
                            <button
                              type="button"
                              className="text-cyan hover:underline"
                              onClick={() => {
                                setOpenId(r.doc);
                                setTab("sources");
                              }}
                            >
                              Open source document →
                            </button>
                          </div>
                        </article>
                      ))}
                    </div>
                  )}
                </section>
              )}
            </div>
          )}
        </Tabs>
      )}
    </div>
  );
}
