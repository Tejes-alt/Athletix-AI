import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { Empty, ErrorNote, Loading, PageHeader } from "../components/ui";
import type { PersonalRecord } from "../types/training";

type VolPoint = { week: string; volume_kg: number; sessions: number; sets: number };
type Adherence = { period_days: number; total_sessions: number; completed_sessions: number; adherence_percentage: number; by_status: Record<string, number> };

export function TrainingAnalytics() {
  const { authFetch, user } = useAuth();
  const [days, setDays] = useState(90);
  const [volume, setVolume] = useState<VolPoint[]>([]);
  const [adherence, setAdherence] = useState<Adherence | null>(null);
  const [records, setRecords] = useState<PersonalRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const [vR, aR, pR] = await Promise.all([
        authFetch(`/api/v1/training/analytics/volume?days=${days}`),
        authFetch(`/api/v1/training/analytics/adherence?days=${days}`),
        authFetch("/api/v1/training/records"),
      ]);
      if (!vR.ok || !aR.ok || !pR.ok) throw new Error("Failed to load analytics");
      setVolume((await vR.json()).points || []);
      setAdherence(await aR.json());
      setRecords((await pR.json()).items || []);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Error loading analytics");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (user) load();
    else setLoading(false);
  }, [user, days]);

  if (!user) return <Empty>Please <Link to="/login" className="link">sign in</Link> to view training analytics.</Empty>;
  if (loading) return <Loading>Loading analytics…</Loading>;

  const maxVol = Math.max(1, ...volume.map((v) => v.volume_kg));

  return (
    <div className="space-y-6">
      <PageHeader
        title="Training Analytics"
        actions={
          <select aria-label="Date range" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            <option value={30}>Last 30 days</option>
            <option value={90}>Last 90 days</option>
            <option value={180}>Last 180 days</option>
            <option value={365}>Last 365 days</option>
          </select>
        }
      >
        Backend-aggregated volume, adherence, and verified personal records from completed sessions.
      </PageHeader>

      {error && <ErrorNote onRetry={load}>{error}</ErrorNote>}

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="card">
          <p className="text-sm text-muted">Adherence ({days}d)</p>
          <p className="font-display text-3xl font-semibold text-good">{adherence?.adherence_percentage ?? 0}%</p>
        </div>
        <div className="card">
          <p className="text-sm text-muted">Completed Sessions</p>
          <p className="font-display text-3xl font-semibold text-cyan">{adherence?.completed_sessions ?? 0} / {adherence?.total_sessions ?? 0}</p>
        </div>
        <div className="card">
          <p className="text-sm text-muted">Personal Records</p>
          <p className="font-display text-3xl font-semibold text-violet">{records.length}</p>
        </div>
      </div>

      {/* Weekly Volume Bar Chart (SVG) */}
      <section className="card space-y-3">
        <h2 className="text-xl">Weekly Training Volume (kg)</h2>
        {volume.length === 0 ? <Empty>Complete a workout session to populate weekly volume trends.</Empty> : (
          <div className="overflow-x-auto">
            <div className="flex items-end gap-3 h-48 min-w-[300px] pt-6">
              {volume.map((pt) => {
                const pct = Math.max(4, Math.round((pt.volume_kg / maxVol) * 100));
                return (
                  <div key={pt.week} className="flex flex-1 flex-col items-center gap-1 text-xs">
                    <span className="text-slate-300">{Math.round(pt.volume_kg)}</span>
                    <div className="w-full max-w-[48px] rounded-t bg-cyan" style={{ height: `${pct}%` }} title={`${pt.week}: ${pt.volume_kg} kg (${pt.sessions} sessions)`} />
                    <span className="text-muted">{pt.week.slice(5)}</span>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </section>

      {/* Personal Records Table */}
      <section className="card space-y-3">
        <h2 className="text-xl">Personal Records</h2>
        {records.length === 0 ? <Empty>No personal records recorded yet.</Empty> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr>
                  <th>Exercise</th>
                  <th>Record Type</th>
                  <th>Value</th>
                  <th>Achieved</th>
                </tr>
              </thead>
              <tbody>
                {records.map((r, i) => (
                  <tr key={`${r.exercise_id}-${r.record_type}-${i}`}>
                    <td className="font-medium">{r.exercise_name}</td>
                    <td className="text-muted">{r.record_type.replace(/_/g, " ")}</td>
                    <td className="font-bold text-good">{r.value}</td>
                    <td className="text-muted">{r.achieved_at.slice(0, 10)}</td>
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
