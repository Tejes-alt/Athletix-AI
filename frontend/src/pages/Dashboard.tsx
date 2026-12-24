import { useApi } from "../services/useApi";
import type { Health, Sport } from "../types/api";

export function Dashboard() {
  const sports = useApi<Sport[]>("/api/v1/sports");
  const health = useApi<Health>("/health");
  return (
    <>
      <h1 className="text-4xl font-bold">Your personal AI sports scientist</h1>
      <p className="mt-2 text-slate-300">Technique analysis is not available yet. This is the platform foundation.</p>
      <h2 className="mb-3 mt-10 text-xl font-medium">Sports</h2>
      {sports.loading && <div className="h-24 animate-pulse rounded-xl bg-panel" />}
      {sports.error && <p role="alert">Could not load sports ({sports.error}). Start the backend and reload.</p>}
      <ul className="divide-y divide-white/10 border-y border-white/10">
        {sports.data?.map((s) => (
          <li key={s.slug} className="flex justify-between py-3"><span>{s.name}</span>
            <span className={s.analysis_available ? "text-good" : "text-slate-400"}>{s.analysis_available ? "Ready" : "Coming soon"}</span></li>
        ))}
      </ul>
      <h2 className="mb-3 mt-10 text-xl font-medium">System status</h2>
      {health.data ? Object.entries(health.data.services).map(([k, v]) => (
        <p key={k} className={v ? "text-good" : "text-amber-300"}>{k}: {v ? "connected" : "unavailable"}</p>
      )) : <p>{health.error ? "Backend unreachable" : "Checking…"}</p>}
    </>
  );
}
