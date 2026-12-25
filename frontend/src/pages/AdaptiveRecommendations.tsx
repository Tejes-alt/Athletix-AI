import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Check, Clock, ShieldAlert, X } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { Empty, ErrorNote, Loading, PageHeader } from "../components/ui";
import type { AdaptiveRecommendation } from "../types/training";

export function AdaptiveRecommendations() {
  const { authFetch, user } = useAuth();
  const [items, setItems] = useState<AdaptiveRecommendation[]>([]);
  const [filter, setFilter] = useState("pending");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = () => {
    setLoading(true);
    const qs = filter ? `?status=${filter}` : "";
    authFetch(`/api/v1/training/recommendations${qs}`)
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((d) => setItems(d.items || []))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (user) load();
    else setLoading(false);
  }, [user, filter]);

  const decide = async (id: string, action: "accept" | "reject" | "defer") => {
    const r = await authFetch(`/api/v1/training/recommendations/${id}/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    if (r.ok) load();
    else setError(`Action failed (HTTP ${r.status})`);
  };

  if (!user) return <Empty>Please <Link to="/login" className="link">sign in</Link> to view recommendations.</Empty>;

  return (
    <div className="space-y-6">
      <PageHeader title="Adaptive Recommendations">
        Deterministic, explainable training adjustments. Active plans only change when you explicitly accept.
      </PageHeader>

      <div className="flex flex-wrap gap-2">
        {["pending", "accepted", "rejected", "deferred", ""].map((s) => (
          <button key={s || "all"} type="button" onClick={() => setFilter(s)} className={filter === s ? "btn-primary text-sm" : "btn-secondary text-sm"}>
            {s || "All"}
          </button>
        ))}
      </div>

      {error && <ErrorNote onRetry={load}>{error}</ErrorNote>}
      {loading ? <Loading>Loading recommendations…</Loading> : items.length === 0 ? (
        <Empty>No {filter || ""} adaptive recommendations right now. Complete a workout to generate fresh feedback.</Empty>
      ) : (
        <div className="space-y-4">
          {items.map((rec) => (
            <div key={rec.recommendation_id} className={`card space-y-3 ${rec.recommendation_type === "stop_exercise_safety" ? "border-amber-400/70" : ""}`}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <h2 className="flex items-center gap-2 text-xl">
                    {rec.recommendation_type === "stop_exercise_safety" && <ShieldAlert size={18} className="text-amber-300" />}
                    {rec.title}
                  </h2>
                  <p className="text-xs text-muted">
                    {rec.recommendation_type.replace(/_/g, " ")} · confidence {Math.round(rec.confidence * 100)}% · {rec.created_at.slice(0, 10)}
                  </p>
                </div>
                <span className="rounded bg-raised px-2 py-0.5 text-xs font-bold">{rec.status}</span>
              </div>
              <p className="text-slate-200">{rec.reason}</p>
              <div className="grid gap-2 sm:grid-cols-2 text-xs">
                <div className="rounded bg-night p-2.5">
                  <p className="font-bold text-muted mb-1">Original Prescription</p>
                  <pre className="whitespace-pre-wrap text-slate-300">{JSON.stringify(rec.original_prescription, null, 2)}</pre>
                </div>
                <div className="rounded bg-night p-2.5">
                  <p className="font-bold text-cyan mb-1">Proposed Adjustment</p>
                  <pre className="whitespace-pre-wrap text-slate-200">{JSON.stringify(rec.proposed_prescription, null, 2)}</pre>
                </div>
              </div>
              {rec.status === "pending" && (
                <div className="flex flex-wrap gap-2">
                  <button type="button" onClick={() => decide(rec.recommendation_id, "accept")} className="btn-primary text-sm"><Check size={14} /> Accept</button>
                  <button type="button" onClick={() => decide(rec.recommendation_id, "defer")} className="btn-secondary text-sm"><Clock size={14} /> Defer</button>
                  <button type="button" onClick={() => decide(rec.recommendation_id, "reject")} className="btn-secondary text-sm text-red-300"><X size={14} /> Reject</button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
