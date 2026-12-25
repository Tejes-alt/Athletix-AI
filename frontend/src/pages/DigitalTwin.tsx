import { useEffect, useState } from "react";
import { Box, GitCompare, History, RefreshCw, RotateCcw, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { AuthGate, Badge, Empty, ErrorNote, KpiCard, Loading, PageHeader } from "../components/ui";

type Twin = {
  version_number: number;
  overall_performance_score: number | null;
  overall_score_provenance: string;
  confidence: string;
  data_sources: string[];
  change_summary: string;
  updated_at: string;
  dimensions: Record<string, Record<string, unknown>>;
};

type Snapshot = {
  snapshot_id: string;
  version_number: number;
  overall_performance_score: number | null;
  change_summary: string;
  created_at: string;
};

export function DigitalTwin() {
  const { authFetch, user } = useAuth();
  const [twin, setTwin] = useState<Twin | null>(null);
  const [snaps, setSnaps] = useState<Snapshot[]>([]);
  const [cmp, setCmp] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const [tR, hR, cR] = await Promise.all([
        authFetch("/api/v1/digital-twin"),
        authFetch("/api/v1/digital-twin/history"),
        authFetch("/api/v1/digital-twin/compare"),
      ]);
      if (!tR.ok) throw new Error(`HTTP ${tR.status}`);
      setTwin(await tR.json());
      if (hR.ok) setSnaps((await hR.json()).items || []);
      if (cR.ok) setCmp(await cR.json());
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load Digital Twin");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (user) load();
    else setLoading(false);
  }, [user]);

  const recalc = async () => {
    setBusy(true);
    setMsg("");
    setError("");
    try {
      const r = await authFetch("/api/v1/digital-twin/recalculate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ event_type: "manual_recalculate", force_snapshot: true }),
      });
      if (!r.ok) throw new Error(`Recalculate failed (HTTP ${r.status})`);
      setMsg("Digital Twin recalculated and snapshot saved.");
      await load();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Recalculate failed");
    } finally {
      setBusy(false);
    }
  };

  const restore = async (snapshotId: string) => {
    if (!window.confirm("Restore this Digital Twin snapshot as the active version?")) return;
    setBusy(true);
    setMsg("");
    try {
      const r = await authFetch(`/api/v1/digital-twin/snapshots/${encodeURIComponent(snapshotId)}/restore`, {
        method: "POST",
      });
      if (!r.ok) throw new Error(`Restore failed (HTTP ${r.status})`);
      setMsg("Snapshot restored.");
      await load();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Restore failed");
    } finally {
      setBusy(false);
    }
  };

  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Performance Model" title="Digital Twin">
          Versioned, provenance-tagged athlete performance representation built strictly from recorded data.
        </PageHeader>
        <AuthGate
          title="Sign in to inspect your Digital Twin"
          description="View your baseline attributes, longitudinal version history, provenance sources, and historical comparisons."
        />
      </div>
    );
  }
  if (loading) return <Loading>Loading Digital Twin…</Loading>;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Performance Model"
        title="Digital Twin"
        actions={
          <button type="button" disabled={busy} onClick={recalc} className="btn-primary">
            <RefreshCw size={15} className={busy ? "animate-spin" : ""} aria-hidden="true" />
            {busy ? "Updating…" : "Recalculate Snapshot"}
          </button>
        }
      >
        Versioned, provenance-tagged athlete performance model built strictly from recorded training, recovery, and biomechanics data. Not a medical diagnosis.
      </PageHeader>

      {error && <ErrorNote onRetry={load}>{error}</ErrorNote>}
      {msg && (
        <p role="status" className="rounded-card border border-lime/30 bg-lime-soft px-4 py-2.5 text-sm text-lime">
          {msg}
        </p>
      )}

      {twin && (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard label="Model Version" value={`v${twin.version_number}`} icon={Box} accent="lime" footer={`Updated ${twin.updated_at?.slice(0, 10) ?? ""}`} />
            <KpiCard
              label="Overall Score"
              value={twin.overall_performance_score !== null ? twin.overall_performance_score.toFixed(1) : "—"}
              unit="/ 100"
              icon={ShieldCheck}
              accent="cyan"
            />
            <KpiCard label="Confidence" value={twin.confidence.toUpperCase()} icon={ShieldCheck} accent="lime" footer="Reflects data completeness" />
            <KpiCard label="Provenance" value={twin.overall_score_provenance} icon={History} accent="cyan" footer={twin.data_sources?.join(", ") || "No sources yet"} />
          </div>

          {/* Attribute Dimensions */}
          <div className="grid gap-4 md:grid-cols-2">
            {Object.entries(twin.dimensions || {}).map(([dim, vals]) => (
              <section key={dim} className="card space-y-3 text-sm">
                <div className="flex items-center justify-between gap-2 border-b border-line/70 pb-2.5">
                  <h2 className="font-display text-lg font-semibold capitalize text-ink">{dim.replace(/_/g, " ")}</h2>
                  <Badge tone="cyan">{String(vals.provenance ?? "unknown")}</Badge>
                </div>
                <dl className="grid grid-cols-2 gap-x-4 gap-y-2.5">
                  {Object.entries(vals)
                    .filter(([k]) => k !== "provenance")
                    .map(([k, v]) => (
                      <div key={k} className="border-b border-line/40 pb-1.5">
                        <dt className="font-mono text-[10.5px] uppercase tracking-wider text-muted">{k.replace(/_/g, " ")}</dt>
                        <dd className="mt-0.5 font-mono text-sm font-medium text-ink">
                          {v === null || v === undefined ? "—" : Array.isArray(v) ? v.join(", ") || "—" : String(v)}
                        </dd>
                      </div>
                    ))}
                </dl>
              </section>
            ))}
          </div>
        </>
      )}

      {/* Version Diff */}
      {cmp && cmp.status === "ok" && (
        <section className="card space-y-3">
          <h2 className="flex items-center gap-2 font-display text-lg font-semibold">
            <GitCompare size={17} className="text-lime" aria-hidden="true" />
            Latest Comparison (v{String(cmp.from_version)} → v{String(cmp.to_version)})
          </h2>
          <div className="grid gap-3 sm:grid-cols-4 text-sm">
            {[
              ["Score Δ", cmp.overall_score_delta, "text-lime"],
              ["Weekly Volume Δ (kg)", cmp.weekly_volume_delta_kg, "text-cyan"],
              ["Consistency Δ", cmp.consistency_delta, "text-ink"],
              ["Readiness Δ", cmp.readiness_delta, "text-ink"],
            ].map(([lbl, val, cls]) => (
              <div key={String(lbl)} className="rounded-xl border border-line bg-obsidian/60 p-3.5">
                <p className="font-mono text-[10.5px] uppercase tracking-wider text-muted">{String(lbl)}</p>
                <p className={`mt-1 font-mono text-lg font-semibold tabular-nums ${String(cls)}`}>
                  {val === null || val === undefined ? "—" : String(val)}
                </p>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Snapshot History */}
      <section className="card space-y-3">
        <h2 className="font-display text-lg font-semibold">Snapshot History</h2>
        {snaps.length === 0 ? (
          <Empty>No snapshots recorded yet. Click Recalculate Snapshot to record your baseline.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="text-sm">
              <thead>
                <tr>
                  <th>Version</th>
                  <th>Score</th>
                  <th>Summary</th>
                  <th>Recorded</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {snaps.map((s) => (
                  <tr key={s.snapshot_id}>
                    <td className="font-mono text-lime">v{s.version_number}</td>
                    <td className="font-mono tabular-nums">{s.overall_performance_score ?? "—"}</td>
                    <td className="text-slate-300">{s.change_summary}</td>
                    <td className="font-mono text-xs text-muted">{s.created_at?.slice(0, 16).replace("T", " ")}</td>
                    <td>
                      <button
                        type="button"
                        disabled={busy || twin?.version_number === s.version_number}
                        onClick={() => restore(s.snapshot_id)}
                        className="btn-secondary min-h-[2rem] px-2.5 py-1 text-xs"
                      >
                        <RotateCcw size={12} aria-hidden="true" />
                        Restore
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
