import { useEffect, useState } from "react";
import { Download, Eye, FileText } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { triggerBlobDownload } from "../services/apiClient";
import { AuthGate, Badge, Empty, ErrorNote, Loading, PageHeader } from "../components/ui";

type Report = {
  report_id: string;
  report_type: string;
  title: string;
  period_days: number;
  created_at: string;
};

export function Reports() {
  const { authFetch, user } = useAuth();
  const [items, setItems] = useState<Report[]>([]);
  const [preview, setPreview] = useState<Record<string, unknown> | null>(null);
  const [type, setType] = useState("weekly");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [downloading, setDownloading] = useState<string>("");
  const [error, setError] = useState("");

  const load = () => {
    setLoading(true);
    setError("");
    authFetch("/api/v1/evolution/reports")
      .then(async (r) => {
        if (!r.ok) throw new Error(`Failed to load reports (HTTP ${r.status})`);
        return r.json();
      })
      .then((d) => setItems(d.items || []))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (user) load();
    else setLoading(false);
  }, [user]);

  const generate = async () => {
    setBusy(true);
    setError("");
    try {
      const r = await authFetch("/api/v1/evolution/reports/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ report_type: type }),
      });
      if (!r.ok) throw new Error(`Report generation failed (HTTP ${r.status})`);
      load();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Report generation failed");
    } finally {
      setBusy(false);
    }
  };

  const download = async (reportId: string, fmt: "pdf" | "json") => {
    setDownloading(`${reportId}-${fmt}`);
    setError("");
    try {
      const r = await authFetch(`/api/v1/evolution/reports/${reportId}/download?format=${fmt}`);
      if (!r.ok) throw new Error(`Download failed (HTTP ${r.status})`);
      triggerBlobDownload(await r.blob(), `${reportId}.${fmt}`);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Download failed");
    } finally {
      setDownloading("");
    }
  };

  const viewPreview = async (reportId: string) => {
    setError("");
    const r = await authFetch(`/api/v1/evolution/reports/${reportId}`);
    if (r.ok) setPreview(await r.json());
    else setError(`Could not load report preview (HTTP ${r.status})`);
  };

  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Export Studio" title="Evolution Reports">
          Generate downloadable PDF and structured JSON development reports grounded in your recorded data.
        </PageHeader>
        <AuthGate title="Sign in to generate reports" description="Create, preview, and export weekly, monthly, Digital Twin, and biomechanics reports." />
      </div>
    );
  }
  if (loading) return <Loading>Loading reports…</Loading>;

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Export Studio" title="Evolution Reports">
        Generate, preview, and export PDF or structured JSON development reports grounded in your real data.
      </PageHeader>
      {error && <ErrorNote onRetry={load}>{error}</ErrorNote>}

      <div className="card flex flex-wrap items-center gap-3">
        <select value={type} onChange={(e) => setType(e.target.value)} aria-label="Report type">
          <option value="weekly">Weekly Development Report</option>
          <option value="monthly">Monthly Performance Report</option>
          <option value="quarterly">Quarterly Evolution Report</option>
          <option value="digital_twin">Digital Twin Snapshot Report</option>
          <option value="goal_progress">Goal Progress Report</option>
          <option value="biomechanics">Biomechanics Development Report</option>
          <option value="consistency">Training Consistency Report</option>
        </select>
        <button type="button" disabled={busy} onClick={generate} className="btn-primary">
          <FileText size={15} aria-hidden="true" />
          {busy ? "Generating…" : "Generate Report"}
        </button>
      </div>

      {items.length === 0 ? (
        <Empty icon={FileText} title="No reports generated yet">
          Choose a report type above to build your first performance export.
        </Empty>
      ) : (
        <div className="space-y-3">
          {items.map((rep) => (
            <article key={rep.report_id} className="card flex flex-wrap items-center justify-between gap-4">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="font-display text-base font-semibold text-ink">{rep.title}</p>
                  <Badge tone="cyan">{rep.report_type.replace(/_/g, " ")}</Badge>
                </div>
                <p className="font-mono text-xs text-muted">
                  {rep.period_days} days · {rep.created_at.slice(0, 19).replace("T", " ")} UTC
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={() => viewPreview(rep.report_id)} className="btn-secondary min-h-[2.25rem] px-3 text-xs">
                  <Eye size={14} aria-hidden="true" />
                  Preview
                </button>
                <button
                  type="button"
                  disabled={downloading === `${rep.report_id}-pdf`}
                  onClick={() => download(rep.report_id, "pdf")}
                  className="btn-primary min-h-[2.25rem] px-3 text-xs"
                >
                  <Download size={14} aria-hidden="true" />
                  {downloading === `${rep.report_id}-pdf` ? "Downloading…" : "PDF"}
                </button>
                <button
                  type="button"
                  disabled={downloading === `${rep.report_id}-json`}
                  onClick={() => download(rep.report_id, "json")}
                  className="btn-secondary min-h-[2.25rem] px-3 text-xs"
                >
                  <Download size={14} aria-hidden="true" />
                  {downloading === `${rep.report_id}-json` ? "Downloading…" : "JSON"}
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      {preview && (
        <section className="card space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-lg font-semibold">Report Preview</h2>
            <button type="button" onClick={() => setPreview(null)} className="btn-secondary min-h-[2rem] px-3 text-xs">
              Close preview
            </button>
          </div>
          <pre className="max-h-96 overflow-auto rounded-xl border border-line bg-obsidian p-4 font-mono text-xs text-slate-200">
            {JSON.stringify(preview, null, 2)}
          </pre>
        </section>
      )}
    </div>
  );
}
