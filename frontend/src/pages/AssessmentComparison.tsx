import { useEffect, useState } from "react";
import { useAuth } from "../context/AuthContext";
import { AuthGate, Badge, Empty, ErrorNote, Loading, PageHeader } from "../components/ui";

type Item = { assessment_id: string; exercise: string; camera_view: string; model_version: string; created_at: string };
type Comparison = { comparison_id: string; compatible: boolean; compatibility_warnings: string[]; assessments: Item[] };

export function AssessmentComparison() {
  const { authFetch, user } = useAuth();
  const [items, setItems] = useState<Item[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [result, setResult] = useState<Comparison | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!user) {
      setLoading(false);
      return;
    }
    authFetch("/api/v1/biomechanics/history")
      .then((r) => r.json())
      .then((d) => setItems(d.items || []))
      .finally(() => setLoading(false));
  }, [user]);

  const toggle = (id: string) => {
    setSelected((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(-4)));
  };

  const runCompare = async () => {
    setError("");
    const r = await authFetch("/api/v1/biomechanics/compare", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ assessment_ids: selected }),
    });
    if (!r.ok) {
      setError(`Compare failed (HTTP ${r.status})`);
      return;
    }
    setResult(await r.json());
  };

  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Compatibility Check" title="Assessment Comparison">
          Select 2–4 video assessments to verify compatibility across exercise, camera view, and model version.
        </PageHeader>
        <AuthGate title="Sign in to compare assessments" description="Verify camera-view and model compatibility before interpreting longitudinal biomechanical changes." />
      </div>
    );
  }
  if (loading) return <Loading>Loading assessments…</Loading>;

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Compatibility Check" title="Assessment Comparison">
        Select 2–4 assessments to check compatibility across exercise, camera view, and model version.
      </PageHeader>
      {error && <ErrorNote>{error}</ErrorNote>}

      {items.length < 2 ? (
        <Empty>Upload at least 2 video assessments to compare.</Empty>
      ) : (
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-2">
            {items.map((it) => {
              const checked = selected.includes(it.assessment_id);
              return (
                <label
                  key={it.assessment_id}
                  className={`flex cursor-pointer items-center gap-3 rounded-card border p-4 text-sm transition-colors ${
                    checked ? "border-lime/40 bg-lime-soft/30" : "border-line bg-surface hover:border-edge"
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => toggle(it.assessment_id)}
                    className="h-4 w-4 min-h-0 accent-lime"
                  />
                  <span>
                    <strong className="capitalize text-ink">{it.exercise.replace(/_/g, " ")}</strong> ·{" "}
                    <span className="text-muted">{it.camera_view} view · {it.model_version} · {it.created_at.slice(0, 10)}</span>
                  </span>
                </label>
              );
            })}
          </div>
          <button type="button" disabled={selected.length < 2} onClick={runCompare} className="btn-primary">
            Compare Selected ({selected.length})
          </button>
        </div>
      )}

      {result && (
        <section className="card space-y-3 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-lg font-semibold">
              {result.compatible ? "Compatible Comparison" : "Compatibility Warnings Detected"}
            </h2>
            <Badge tone={result.compatible ? "lime" : "warn"}>
              {result.compatible ? "Compatible" : "Warnings"}
            </Badge>
          </div>
          {result.compatibility_warnings.map((w, i) => (
            <p key={i} className="text-xs text-warn">• {w}</p>
          ))}
          <div className="grid gap-3 md:grid-cols-2">
            {result.assessments.map((a) => (
              <div key={a.assessment_id} className="rounded-xl border border-line bg-obsidian/60 p-3.5">
                <p className="font-medium capitalize text-ink">{a.exercise.replace(/_/g, " ")} ({a.camera_view})</p>
                <p className="font-mono text-xs text-muted">{a.model_version} · {a.created_at.slice(0, 10)}</p>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
