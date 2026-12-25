import { useEffect, useState } from "react";
import { useAuth } from "../context/AuthContext";
import { AuthGate, Badge, Loading, PageHeader } from "../components/ui";

type Sport = {
  sport_id: string;
  name: string;
  analyzer_version: string;
  supported_movements: string[];
  recommended_camera_views: string[];
};

export function SportIntelligence() {
  const { authFetch, user } = useAuth();
  const [sports, setSports] = useState<Sport[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!user) {
      setLoading(false);
      return;
    }
    authFetch("/api/v1/biomechanics/sports")
      .then((r) => r.json())
      .then((d) => setSports(d.items || []))
      .finally(() => setLoading(false));
  }, [user]);

  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Analyzer Registry" title="Multi-Sport Intelligence">
          Modular sport-specific movement profiles, recommended camera views, and analyzer versions.
        </PageHeader>
        <AuthGate title="Sign in to explore sport analyzers" description="Browse supported movements and camera guidance for each registered sport." />
      </div>
    );
  }
  if (loading) return <Loading>Loading sport profiles…</Loading>;

  return (
    <div className="space-y-6">
      <PageHeader eyebrow="Analyzer Registry" title="Multi-Sport Intelligence">
        Modular sport-specific movement profiles, recommended camera views, and analyzer versions.
      </PageHeader>
      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {sports.map((s) => (
          <article key={s.sport_id} className="card space-y-3 text-sm">
            <div className="flex items-start justify-between gap-2">
              <h2 className="font-display text-lg font-semibold text-ink">{s.name}</h2>
              <Badge tone="lime">{s.analyzer_version}</Badge>
            </div>
            <p className="font-mono text-xs text-muted">Views: {s.recommended_camera_views.join(", ")}</p>
            <div className="flex flex-wrap gap-1.5">
              {s.supported_movements.map((m) => (
                <span key={m} className="rounded-md border border-line bg-obsidian px-2 py-0.5 font-mono text-[11px] text-slate-300">
                  {m.replace(/_/g, " ")}
                </span>
              ))}
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
