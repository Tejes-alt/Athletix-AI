import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { GitCompare, Layers, Play, Sparkles, Upload } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { AuthGate, Badge, Empty, ErrorNote, Loading, PageHeader } from "../components/ui";
import {
  PoseVisualizer,
  extractAngleDeg,
  type JointAngleMeasurement,
  type LandmarkPoint,
} from "../components/PoseVisualizer";

type Assessment = {
  assessment_id: string;
  asset_id?: string;
  exercise: string;
  sport_id: string;
  camera_view: string;
  model_status: string;
  confidence: string;
  provenance: string;
  frames_sampled: number;
  rep_analysis: { rep_count: number; rom_deg: number | null; tempo_consistency_pct: number | null };
  movement_patterns: { pattern_id: string; title: string; explanation: string }[];
  limitations: string[];
  created_at: string;
};

type TimelineFrame = {
  frame_index?: number;
  timestamp_s?: number;
  timestamp_sec?: number;
  phase?: string;
  angles?: Record<string, JointAngleMeasurement>;
  landmarks?: Record<string, LandmarkPoint>;
};

type Explain = { summary: string; recommendations: string[]; safety_notes: string[]; generation_mode: string };

export function BiomechanicsDashboard() {
  const { authFetch, user } = useAuth();
  const [items, setItems] = useState<Assessment[]>([]);
  const [activeId, setActiveId] = useState<string>("");
  const [timeline, setTimeline] = useState<TimelineFrame[]>([]);
  const [frameIdx, setFrameIdx] = useState<number>(0);
  const [overlayOn, setOverlayOn] = useState(true);
  const [explain, setExplain] = useState<Explain | null>(null);
  const [busyExplain, setBusyExplain] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!user) {
      setLoading(false);
      return;
    }
    authFetch("/api/v1/biomechanics/history")
      .then(async (r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((d) => {
        const list: Assessment[] = d.items || [];
        setItems(list);
        if (list[0]) setActiveId(list[0].assessment_id);
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [user, authFetch]);

  useEffect(() => {
    if (!user || !activeId) {
      setTimeline([]);
      setFrameIdx(0);
      return;
    }
    let alive = true;
    authFetch(`/api/v1/biomechanics/${encodeURIComponent(activeId)}/timeline`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (!alive) return;
        const frames: TimelineFrame[] = Array.isArray(d?.timeline)
          ? d.timeline
          : Array.isArray(d?.frames)
            ? d.frames
            : Array.isArray(d?.items)
              ? d.items
              : [];
        setTimeline(frames);
        setFrameIdx(0);
      })
      .catch(() => {
        if (alive) {
          setTimeline([]);
          setFrameIdx(0);
        }
      });
    return () => {
      alive = false;
    };
  }, [user, activeId, authFetch]);

  const active = useMemo(() => items.find((a) => a.assessment_id === activeId) ?? items[0], [items, activeId]);

  const activeFrame = useMemo(() => {
    if (!timeline.length) return undefined;
    return timeline[Math.min(timeline.length - 1, Math.max(0, frameIdx))];
  }, [timeline, frameIdx]);

  const detectedPhases = useMemo(() => {
    const out: { label: string; idx: number }[] = [];
    const seen = new Set<string>();
    for (let i = 0; i < timeline.length; i++) {
      const p = timeline[i].phase;
      if (p && !seen.has(p)) {
        seen.add(p);
        out.push({ label: p, idx: i });
      }
    }
    return out;
  }, [timeline]);

  const askCoach = async (id: string) => {
    setBusyExplain(true);
    setError("");
    try {
      const r = await authFetch(`/api/v1/biomechanics/${encodeURIComponent(id)}/explain`, { method: "POST" });
      if (!r.ok) throw new Error(`Coach explanation unavailable (HTTP ${r.status})`);
      setExplain(await r.json());
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Explain failed");
    } finally {
      setBusyExplain(false);
    }
  };

  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Motion Intelligence" title="Biomechanics">
          Inspect posture, joint angles, range of motion, and movement confidence across captured assessments.
        </PageHeader>
        <AuthGate
          title="Sign in to open Biomechanics"
          description="View your captured movement timelines, measured joint angles, confidence scores, and AI coaching recommendations."
        />
      </div>
    );
  }
  if (loading) return <Loading>Loading biomechanics assessments…</Loading>;

  const hip = extractAngleDeg(activeFrame?.angles?.left_hip ?? activeFrame?.angles?.right_hip);
  const knee = extractAngleDeg(activeFrame?.angles?.left_knee ?? activeFrame?.angles?.right_knee);
  const ankle = extractAngleDeg(activeFrame?.angles?.left_ankle ?? activeFrame?.angles?.right_ankle);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Motion Intelligence"
        title="Biomechanics"
        actions={
          <>
            <Link to="/biomechanics/compare" className="btn-secondary">
              <GitCompare size={15} aria-hidden="true" />
              Compare
            </Link>
            <Link to="/video-analysis" className="btn-secondary">
              <Play size={15} aria-hidden="true" />
              Open replay
            </Link>
            <Link to="/video-analysis" className="btn-primary">
              <Upload size={15} aria-hidden="true" />
              Upload Video
            </Link>
          </>
        }
      >
        Inspect posture and lead-leg joint angles across captured movement frames. Non-medical observations grounded in recorded video data.
      </PageHeader>

      {error && <ErrorNote>{error}</ErrorNote>}

      {/* Primary Interactive Biomechanics Inspector */}
      <section className="card space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="font-display text-xl font-semibold text-ink capitalize">
              {active ? active.exercise.replace(/_/g, " ") : "Movement Capture"}
            </h2>
            <p className="text-xs text-muted">
              {active
                ? `${active.camera_view} view · ${active.sport_id} · ${active.frames_sampled} frames · provenance: ${active.provenance}`
                : "Upload a movement video to populate measured joint angles and pose overlays"}
            </p>
          </div>
          <button
            type="button"
            aria-pressed={overlayOn}
            onClick={() => setOverlayOn((v) => !v)}
            className={`btn-secondary min-h-[2.35rem] text-xs ${overlayOn ? "border-lime/35 text-lime" : ""}`}
          >
            <Layers size={14} aria-hidden="true" />
            {overlayOn ? "Overlay on" : "Overlay off"}
          </button>
        </div>

        <div className="grid gap-5 lg:grid-cols-[1.65fr_1fr]">
          <div className="min-w-0 space-y-4">
            <PoseVisualizer
              title={active ? active.exercise.replace(/_/g, " ") : "Biomechanics Capture"}
              subtitle={active?.camera_view}
              overlayOn={overlayOn}
              landmarks={activeFrame?.landmarks}
              angles={activeFrame?.angles}
              phaseLabel={activeFrame?.phase}
              emptyLabel="No landmark frames available for this assessment. Upload a movement video in Video Analysis to extract real pose data."
            />

            {timeline.length > 1 && (
              <div className="flex min-w-0 items-center gap-3">
                <input
                  type="range"
                  aria-label="Frame scrubber"
                  min={0}
                  max={timeline.length - 1}
                  step={1}
                  value={Math.min(frameIdx, timeline.length - 1)}
                  onChange={(e) => setFrameIdx(Number(e.target.value))}
                  className="obs-scrubber min-w-0 w-full flex-1"
                />
                <span className="shrink-0 font-mono text-xs text-muted tabular-nums">
                  {frameIdx + 1} / {timeline.length}
                </span>
              </div>
            )}

            {detectedPhases.length > 0 && (
              <div className="flex flex-wrap gap-2" role="group" aria-label="Detected movement phase">
                {detectedPhases.map((phase) => (
                  <button
                    key={phase.label}
                    type="button"
                    aria-pressed={activeFrame?.phase === phase.label}
                    onClick={() => setFrameIdx(phase.idx)}
                    className={`min-h-[2.4rem] rounded-xl px-4 text-xs font-medium transition-all ${
                      activeFrame?.phase === phase.label ? "obs-pill-active" : "obs-pill"
                    }`}
                  >
                    {phase.label}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Right Frame Readout Column */}
          <aside className="flex min-w-0 flex-col justify-between gap-4 rounded-card border border-line bg-obsidian/50 p-5">
            <div className="space-y-4">
              <div>
                <p className="font-mono text-[10.5px] uppercase tracking-[0.16em] text-muted">
                  {activeFrame?.phase ? "Current Phase" : "Frame Inspector"}
                </p>
                <p className="mt-1 font-display text-2xl font-semibold text-ink">
                  {activeFrame?.phase ?? (timeline.length > 0 ? `Frame ${activeFrame?.frame_index ?? frameIdx}` : "No frame loaded")}
                </p>
              </div>

              <dl className="divide-y divide-line/70 text-sm">
                {[
                  ["Hip angle", hip],
                  ["Knee angle", knee],
                  ["Ankle angle", ankle],
                ].map(([label, val]) => (
                  <div key={String(label)} className="flex items-center justify-between py-3">
                    <dt className="text-muted">{String(label)}</dt>
                    <dd className="font-mono text-base font-medium text-lime tabular-nums">
                      {typeof val === "number" ? `${Math.round(val)}°` : "Not measured"}
                    </dd>
                  </div>
                ))}
              </dl>

              {active && (
                <dl className="grid grid-cols-2 gap-2.5 text-xs">
                  <div className="rounded-lg border border-line bg-surface p-2.5">
                    <dt className="font-mono text-[10px] uppercase text-muted">Reps</dt>
                    <dd className="mt-0.5 font-mono text-base text-ink tabular-nums">{active.rep_analysis?.rep_count ?? 0}</dd>
                  </div>
                  <div className="rounded-lg border border-line bg-surface p-2.5">
                    <dt className="font-mono text-[10px] uppercase text-muted">ROM</dt>
                    <dd className="mt-0.5 font-mono text-base text-cyan tabular-nums">
                      {active.rep_analysis?.rom_deg !== null && active.rep_analysis?.rom_deg !== undefined
                        ? `${active.rep_analysis.rom_deg}°`
                        : "—"}
                    </dd>
                  </div>
                  <div className="rounded-lg border border-line bg-surface p-2.5">
                    <dt className="font-mono text-[10px] uppercase text-muted">Consistency</dt>
                    <dd className="mt-0.5 font-mono text-base text-ink tabular-nums">
                      {active.rep_analysis?.tempo_consistency_pct !== null && active.rep_analysis?.tempo_consistency_pct !== undefined
                        ? `${Math.round(active.rep_analysis.tempo_consistency_pct)}%`
                        : "—"}
                    </dd>
                  </div>
                  <div className="rounded-lg border border-line bg-surface p-2.5">
                    <dt className="font-mono text-[10px] uppercase text-muted">Confidence</dt>
                    <dd className="mt-0.5 font-mono text-base text-lime capitalize">{active.confidence}</dd>
                  </div>
                </dl>
              )}

              <p className="text-xs leading-relaxed text-muted">
                Joint angles are only displayed when measured by the backend pose timeline. Use the phase controls to step across the recorded capture.
              </p>
            </div>

            {active && (
              <button
                type="button"
                disabled={busyExplain}
                onClick={() => askCoach(active.assessment_id)}
                className="btn-primary w-full"
              >
                <Sparkles size={15} aria-hidden="true" />
                {busyExplain ? "Analyzing…" : "Explain with AI Coach"}
              </button>
            )}
          </aside>
        </div>
      </section>

      {/* AI Biomechanics Coach Output */}
      {explain && (
        <section className="card border-lime/30 space-y-3 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-display text-lg font-semibold text-lime">AI Biomechanics Coach</h2>
            <Badge tone="cyan">{explain.generation_mode}</Badge>
          </div>
          <p className="leading-relaxed text-ink">{explain.summary}</p>
          <ul className="space-y-1 text-slate-300">
            {explain.recommendations.map((r, i) => (
              <li key={i}>• {r}</li>
            ))}
          </ul>
          {explain.safety_notes[0] && <p className="text-xs text-muted">{explain.safety_notes[0]}</p>}
        </section>
      )}

      {/* Assessment History Grid */}
      <section className="space-y-3">
        <h2 className="font-display text-lg font-semibold">Assessment History</h2>
        {items.length === 0 ? (
          <Empty icon={Play} title="No video assessments yet">
            <Link to="/video-analysis" className="link">Upload your first movement video</Link> to start building your biomechanical record.
          </Empty>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {items.map((a) => {
              const selected = active?.assessment_id === a.assessment_id;
              return (
                <button
                  key={a.assessment_id}
                  type="button"
                  onClick={() => setActiveId(a.assessment_id)}
                  className={`flex flex-col gap-2.5 rounded-card border p-4 text-left text-sm transition-colors ${
                    selected ? "border-lime/40 bg-lime-soft/30" : "border-line bg-surface hover:border-edge"
                  }`}
                >
                  <div className="flex w-full items-center justify-between gap-2">
                    <span className="font-display text-base font-semibold capitalize text-ink">
                      {a.exercise.replace(/_/g, " ")}
                    </span>
                    <Badge tone={selected ? "lime" : "cyan"}>{a.confidence} conf</Badge>
                  </div>
                  <p className="font-mono text-[11px] text-muted">
                    {a.sport_id} · {a.camera_view} view · {a.frames_sampled} frames
                  </p>
                  <p className="font-mono text-xs text-slate-300">
                    Reps: {a.rep_analysis?.rep_count ?? 0} · ROM: {a.rep_analysis?.rom_deg ?? "—"}°
                  </p>
                  {a.limitations?.[0] && <p className="text-[11px] text-amber-200 line-clamp-2">{a.limitations[0]}</p>}
                </button>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}
