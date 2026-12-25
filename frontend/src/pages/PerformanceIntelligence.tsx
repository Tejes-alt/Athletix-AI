import { useEffect, useState } from "react";
import { AlertTriangle, ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { AuthGate, Badge, Empty, ErrorNote, Loading, PageHeader } from "../components/ui";

type Finding = {
  insight_id: string;
  category: string;
  finding: string;
  explanation: string;
  time_period: string;
  confidence: string;
  recommended_next_action: string;
};
type Intel = {
  progressions: Finding[];
  plateaus: Finding[];
  regressions: Finding[];
  strengths: string[];
  weaknesses: string[];
};

export function PerformanceIntelligence() {
  const { authFetch, user } = useAuth();
  const [data, setData] = useState<Intel | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!user) {
      setLoading(false);
      return;
    }
    authFetch("/api/v1/evolution/insights")
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then(setData)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [user]);

  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Analytical Engine" title="Performance Intelligence">
          Explainable progression, plateau, and regression analysis derived from real workout records.
        </PageHeader>
        <AuthGate
          title="Sign in to view Performance Intelligence"
          description="Evidence-backed training effectiveness, strengths, weaknesses, and statistical insights require your workout history."
        />
      </div>
    );
  }
  if (loading) return <Loading>Analyzing performance trends…</Loading>;

  const renderList = (
    title: string,
    items: Finding[],
    tone: "lime" | "warn" | "danger",
    Icon: typeof ArrowUpRight,
  ) => (
    <section className="space-y-3">
      <div className="flex items-center gap-2.5">
        <Icon size={18} className={tone === "lime" ? "text-lime" : tone === "warn" ? "text-warn" : "text-danger"} aria-hidden="true" />
        <h2 className="font-display text-xl font-semibold text-ink">{title}</h2>
        <Badge tone={tone}>{items.length}</Badge>
      </div>
      {items.length === 0 ? (
        <Empty>None detected yet (requires ≥3 recorded sessions per exercise).</Empty>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {items.map((it) => (
            <article key={it.insight_id} className="card space-y-2.5 text-sm">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <p className="font-display text-base font-semibold text-ink">{it.finding}</p>
                <Badge tone={tone}>{it.confidence}</Badge>
              </div>
              <p className="leading-relaxed text-slate-300">{it.explanation}</p>
              <p className="font-mono text-[11px] text-muted">{it.time_period}</p>
              <div className="border-t border-line/70 pt-2 text-xs text-cyan">
                <span className="font-mono uppercase tracking-wider text-muted mr-2">Next action</span>
                {it.recommended_next_action}
              </div>
            </article>
          ))}
        </div>
      )}
    </section>
  );

  return (
    <div className="space-y-7">
      <PageHeader eyebrow="Analytical Engine" title="Performance Intelligence">
        Explainable progression, plateau, and regression analysis derived strictly from real recorded sessions.
      </PageHeader>
      {error && <ErrorNote>{error}</ErrorNote>}

      {data && (
        <>
          {(data.strengths.length > 0 || data.weaknesses.length > 0) && (
            <div className="grid gap-4 md:grid-cols-2">
              <section className="card space-y-2">
                <h2 className="font-display text-base font-semibold text-lime">Identified Strengths</h2>
                {data.strengths.length ? (
                  <ul className="space-y-1 text-sm text-slate-200">
                    {data.strengths.map((s, i) => <li key={i}>• {s}</li>)}
                  </ul>
                ) : (
                  <p className="text-xs text-muted">Insufficient history yet.</p>
                )}
              </section>
              <section className="card space-y-2">
                <h2 className="flex items-center gap-2 font-display text-base font-semibold text-warn">
                  <AlertTriangle size={15} aria-hidden="true" />
                  Focus Areas
                </h2>
                {data.weaknesses.length ? (
                  <ul className="space-y-1 text-sm text-slate-200">
                    {data.weaknesses.map((s, i) => <li key={i}>• {s}</li>)}
                  </ul>
                ) : (
                  <p className="text-xs text-muted">No clear regressions flagged.</p>
                )}
              </section>
            </div>
          )}
          {renderList("Progressions", data.progressions, "lime", ArrowUpRight)}
          {renderList("Potential Plateaus", data.plateaus, "warn", Minus)}
          {renderList("Regressions", data.regressions, "danger", ArrowDownRight)}
        </>
      )}
    </div>
  );
}
