import { useEffect, useRef, useState } from "react";
import { Activity, AlertCircle, Loader2 } from "lucide-react";

export type LandmarkPoint = {
  x: number; // normalized 0..1
  y: number; // normalized 0..1
  visibility?: number;
  detected?: boolean;
};

export type JointAngleMeasurement =
  | number
  | {
      angle_deg?: number | null;
      confidence?: number | null;
      status?: string;
      method?: string;
      frame_index?: number;
      timestamp_s?: number;
    }
  | null
  | undefined;

export function extractAngleDeg(entry: JointAngleMeasurement): number | null {
  if (typeof entry === "number" && Number.isFinite(entry)) return entry;
  if (entry && typeof entry === "object" && typeof entry.angle_deg === "number" && Number.isFinite(entry.angle_deg)) {
    return entry.angle_deg;
  }
  return null;
}

export type PoseVisualizerProps = {
  title: string;
  subtitle?: string;
  captureLabel?: string;
  overlayOn: boolean;
  landmarks?: Record<string, LandmarkPoint | { x?: number; y?: number; visibility?: number; detected?: boolean }>;
  angles?: Record<string, JointAngleMeasurement>;
  videoUrl?: string | null;
  videoLoading?: boolean;
  videoError?: string;
  videoRef?: React.RefObject<HTMLVideoElement>;
  onTimeUpdate?: (timeSec: number) => void;
  onLoadedMetadata?: (durationSec: number) => void;
  emptyLabel?: string;
  phaseLabel?: string;
};

const BONES: [string, string, "lime" | "cyan"][] = [
  ["left_shoulder", "left_hip", "cyan"],
  ["right_shoulder", "right_hip", "cyan"],
  ["left_shoulder", "right_shoulder", "cyan"],
  ["left_hip", "right_hip", "cyan"],
  ["left_hip", "left_knee", "lime"],
  ["left_knee", "left_ankle", "lime"],
  ["right_hip", "right_knee", "lime"],
  ["right_knee", "right_ankle", "lime"],
  ["left_shoulder", "left_elbow", "cyan"],
  ["left_elbow", "left_wrist", "cyan"],
  ["right_shoulder", "right_elbow", "cyan"],
  ["right_elbow", "right_wrist", "cyan"],
  ["nose", "left_shoulder", "cyan"],
  ["nose", "right_shoulder", "cyan"],
];

const MIN_LANDMARK_VISIBILITY = 0.25;

function validPt(
  p: LandmarkPoint | { x?: number; y?: number; visibility?: number; detected?: boolean } | undefined,
): { x: number; y: number; v: number } | null {
  if (!p) return null;
  if (typeof p.x !== "number" || typeof p.y !== "number" || !Number.isFinite(p.x) || !Number.isFinite(p.y)) return null;
  if ("detected" in p && p.detected === false) return null;
  const v = typeof p.visibility === "number" ? p.visibility : 1;
  if (v < MIN_LANDMARK_VISIBILITY) return null;
  return { x: p.x, y: p.y, v };
}

/**
 * Compute the rendered rectangle of an `object-contain` video inside a container box
 * so normalized 0..1 pose landmarks stay aligned with the actual person regardless of aspect ratio.
 */
function computeContainRect(
  containerW: number,
  containerH: number,
  mediaW: number,
  mediaH: number,
): { left: number; top: number; width: number; height: number } {
  if (containerW <= 0 || containerH <= 0 || mediaW <= 0 || mediaH <= 0) {
    return { left: 0, top: 0, width: containerW, height: containerH };
  }
  const containerRatio = containerW / containerH;
  const mediaRatio = mediaW / mediaH;
  if (mediaRatio > containerRatio) {
    const width = containerW;
    const height = containerW / mediaRatio;
    return { left: 0, top: (containerH - height) / 2, width, height };
  }
  const height = containerH;
  const width = containerH * mediaRatio;
  return { left: (containerW - width) / 2, top: 0, width, height };
}

/**
 * Gridded Obsidian capture viewport matching the approved Biomechanics / Video Analysis frame.
 * Strictly renders real landmark/video data provided by the caller — never fabricates skeletal readings.
 */
export function PoseVisualizer({
  title,
  subtitle,
  captureLabel = "LAB CAPTURE / 01",
  overlayOn,
  landmarks,
  angles,
  videoUrl,
  videoLoading,
  videoError,
  videoRef,
  onTimeUpdate,
  onLoadedMetadata,
  emptyLabel = "Select or upload a movement capture to inspect measured pose landmarks and joint angles.",
  phaseLabel,
}: PoseVisualizerProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [boxSize, setBoxSize] = useState({ w: 640, h: 400 });
  const [videoSize, setVideoSize] = useState({ w: 0, h: 0 });

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const update = () => setBoxSize({ w: el.clientWidth, h: el.clientHeight });
    update();
    if (typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    if (!videoUrl) setVideoSize({ w: 0, h: 0 });
  }, [videoUrl]);

  const hasLandmarks = Boolean(
    landmarks && Object.values(landmarks).some((p) => validPt(p) !== null),
  );
  const kneeAngle = extractAngleDeg(angles?.left_knee ?? angles?.right_knee ?? angles?.knee);
  const rect = videoSize.w > 0 && videoSize.h > 0
    ? computeContainRect(boxSize.w, boxSize.h, videoSize.w, videoSize.h)
    : { left: 0, top: 0, width: boxSize.w, height: boxSize.h };
  const svgW = Math.max(1, rect.width);
  const svgH = Math.max(1, rect.height);

  return (
    <div className="relative min-w-0 w-full overflow-hidden rounded-card border border-line bg-obsidian bg-obs-grid">
      {/* Top telemetry label */}
      <div className="pointer-events-none absolute left-4 top-3 z-10 flex items-center gap-3">
        <span className="font-mono text-[11px] uppercase tracking-[0.16em] text-muted">{captureLabel}</span>
        {phaseLabel && (
          <span className="rounded border border-lime/25 bg-lime-soft/80 px-2 py-0.5 font-mono text-[10px] uppercase tracking-wider text-lime">
            {phaseLabel}
          </span>
        )}
      </div>

      <div ref={containerRef} className="relative aspect-[16/10] w-full min-h-[260px] max-h-[420px]">
        {videoUrl ? (
          <video
            ref={videoRef}
            src={videoUrl}
            playsInline
            muted
            className="h-full w-full object-contain bg-obsidian/70"
            onTimeUpdate={(e) => onTimeUpdate?.(e.currentTarget.currentTime)}
            onLoadedMetadata={(e) => {
              setVideoSize({ w: e.currentTarget.videoWidth, h: e.currentTarget.videoHeight });
              onLoadedMetadata?.(e.currentTarget.duration);
            }}
          />
        ) : null}

        {/* Aligned pose overlay SVG matching the rendered video content rectangle */}
        <svg
          viewBox={`0 0 ${svgW} ${svgH}`}
          style={{ left: rect.left, top: rect.top, width: rect.width, height: rect.height }}
          className="pointer-events-none absolute"
          role="img"
          aria-label={`${title} ${subtitle ?? ""}`.trim()}
        >
          {/* Baseline grid accent */}
          <line x1={svgW * 0.08} y1={svgH * 0.9} x2={svgW * 0.92} y2={svgH * 0.9} stroke="#56D6E8" strokeWidth="1" strokeDasharray="6 6" opacity="0.4" />

          {overlayOn && hasLandmarks && landmarks && (
            <g>
              {BONES.map(([a, b, tone]) => {
                const pa = validPt(landmarks[a]);
                const pb = validPt(landmarks[b]);
                if (!pa || !pb) return null;
                const opacity = Math.min(1, Math.max(0.35, Math.min(pa.v, pb.v)));
                return (
                  <g key={`${a}-${b}`} opacity={opacity}>
                    <line
                      x1={pa.x * svgW}
                      y1={pa.y * svgH}
                      x2={pb.x * svgW}
                      y2={pb.y * svgH}
                      stroke="rgba(135,147,163,0.22)"
                      strokeWidth="12"
                      strokeLinecap="round"
                    />
                    <line
                      x1={pa.x * svgW}
                      y1={pa.y * svgH}
                      x2={pb.x * svgW}
                      y2={pb.y * svgH}
                      stroke={tone === "lime" ? "#C6F36A" : "#56D6E8"}
                      strokeWidth="2.4"
                      strokeLinecap="round"
                    />
                  </g>
                );
              })}

              {Object.entries(landmarks).map(([name, raw]) => {
                const pt = validPt(raw);
                if (!pt) return null;
                return (
                  <g key={name} opacity={Math.min(1, Math.max(0.4, pt.v))}>
                    <circle cx={pt.x * svgW} cy={pt.y * svgH} r="6.5" fill="#C6F36A" opacity="0.18" />
                    <circle cx={pt.x * svgW} cy={pt.y * svgH} r="3.2" fill="#C6F36A" stroke="#090B0F" strokeWidth="1.5" />
                  </g>
                );
              })}

              {typeof kneeAngle === "number" && (() => {
                const k = validPt(landmarks.left_knee) ?? validPt(landmarks.right_knee);
                if (!k) return null;
                return (
                  <text
                    x={Math.min(svgW - 44, k.x * svgW + 14)}
                    y={Math.max(24, k.y * svgH + 5)}
                    fill="#C6F36A"
                    fontFamily="IBM Plex Mono, monospace"
                    fontSize="15"
                    fontWeight="600"
                  >
                    {Math.round(kneeAngle)}°
                  </text>
                );
              })()}
            </g>
          )}
        </svg>

        {videoLoading && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-obsidian/70 text-center">
            <Loader2 size={20} className="animate-spin text-lime" aria-hidden="true" />
            <p className="font-mono text-xs text-muted">Loading protected video…</p>
          </div>
        )}

        {videoError && !videoLoading && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-obsidian/80 p-6 text-center">
            <AlertCircle size={20} className="text-danger" aria-hidden="true" />
            <p className="max-w-sm text-xs text-danger">{videoError}</p>
          </div>
        )}

        {!videoUrl && !videoLoading && !videoError && !hasLandmarks && (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 p-6 text-center">
            <span className="inline-flex h-12 w-12 items-center justify-center rounded-2xl border border-line bg-surface/90 text-muted">
              <Activity size={20} aria-hidden="true" />
            </span>
            <div className="space-y-1">
              <p className="font-display text-base font-medium text-ink">No pose frames loaded</p>
              <p className="max-w-sm text-xs leading-relaxed text-muted">{emptyLabel}</p>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
