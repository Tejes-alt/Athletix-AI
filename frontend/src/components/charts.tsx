import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

// Obsidian Performance palette validated for high contrast & color-vision separation on #10141B surface
export const SERIES = ["#C6F36A", "#56D6E8", "#9B8CF5"];
export type Bar = { label: string; value: number };

function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(320);
  useEffect(() => {
    const o = new ResizeObserver(([e]) => setWidth(Math.max(200, e.contentRect.width)));
    if (ref.current) o.observe(ref.current);
    return () => o.disconnect();
  }, []);
  return [ref, width] as const;
}

function ticks(min: number, max: number, count = 4) {
  const raw = (max - min || 1) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw)!;
  const out = [];
  for (let v = Math.floor(min / step) * step; v < max + step; v += step) {
    out.push(Math.round(v * 100) / 100);
  }
  return out;
}

function Figure({
  title,
  description,
  table,
  empty,
  children,
}: {
  title: string;
  description: string;
  empty?: string | false;
  table: { head: string[]; rows: (string | number)[][] };
  children?: ReactNode;
}) {
  return (
    <figure className="card min-w-0" aria-label={title}>
      <figcaption className="mb-1">
        <h2 className="font-display text-lg font-semibold text-ink">{title}</h2>
        <p className="text-xs text-muted">{description}</p>
      </figcaption>
      {empty ? (
        <p className="py-8 text-center text-sm text-muted">{empty}</p>
      ) : (
        <>
          {children}
          <details className="mt-3 border-t border-line/60 pt-2">
            <summary className="cursor-pointer py-1 font-mono text-xs text-cyan hover:text-ink">
              Data table: {title}
            </summary>
            <div className="mt-2 max-h-64 overflow-auto" tabIndex={0} role="region" aria-label={`${title} data`}>
              <table className="w-full text-sm">
                <thead>
                  <tr>
                    {table.head.map((h) => (
                      <th key={h} scope="col">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {table.rows.map((r, i) => (
                    <tr key={i}>
                      {r.map((c, j) => (
                        <td key={j} className={j > 0 ? "font-mono tabular-nums" : ""}>
                          {c}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </figure>
  );
}

/** Counts per category, sorted by the caller. */
export function BarList({
  title,
  description,
  unit,
  rows,
  empty = "None recorded.",
  color = SERIES[0],
}: {
  title: string;
  description: string;
  unit: string;
  rows: Bar[];
  empty?: string;
  color?: string;
}) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  const total = rows.reduce((s, r) => s + r.value, 0);
  return (
    <Figure
      title={title}
      description={description}
      empty={!rows.length && empty}
      table={{ head: ["Category", unit], rows: rows.map((r) => [r.label, r.value]) }}
    >
      <ul className="mt-4 space-y-3.5">
        {rows.map((r) => (
          <li key={r.label} title={`${r.label}: ${r.value} of ${total} ${unit.toLowerCase()}`}>
            <p className="mb-1.5 flex justify-between gap-3 text-sm">
              <span className="min-w-0 break-words text-ink">{r.label}</span>
              <span className="font-mono text-xs text-muted tabular-nums">{r.value}</span>
            </p>
            <div aria-hidden="true" className="h-2 w-full overflow-hidden rounded-full bg-surface-2">
              <div
                className="h-full rounded-full transition-all duration-300"
                style={{ width: `${(r.value / max) * 100}%`, background: color }}
              />
            </div>
          </li>
        ))}
      </ul>
    </Figure>
  );
}

const day = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const local = (s: string) => new Date(`${s}T12:00`);
const short = (d: Date) => d.toLocaleDateString(undefined, { day: "numeric", month: "short" });

/** Fill quiet days with zero and group long ranges, so spacing on the axis is true to time. */
export function bucket(rows: { day: string; value: number }[]) {
  if (!rows.length) return { unit: "day", bars: [] as Bar[] };
  const first = local(rows[0].day);
  const last = local(rows[rows.length - 1].day);
  const span = Math.round((+last - +first) / 86400000) + 1;
  const unit = span <= 45 ? "day" : span <= 315 ? "week" : "month";
  const start = (d: Date) => {
    const s = new Date(d);
    if (unit === "week") s.setDate(s.getDate() - ((s.getDay() + 6) % 7));
    if (unit === "month") s.setDate(1);
    return s;
  };
  const sums = new Map<string, number>();
  for (const r of rows) {
    const k = day(start(local(r.day)));
    sums.set(k, (sums.get(k) ?? 0) + r.value);
  }
  const bars: Bar[] = [];
  for (
    const d = start(first);
    d <= last;
    unit === "month" ? d.setMonth(d.getMonth() + 1) : d.setDate(d.getDate() + (unit === "week" ? 7 : 1))
  ) {
    bars.push({
      label:
        unit === "month"
          ? d.toLocaleDateString(undefined, { month: "short", year: "numeric" })
          : `${unit === "week" ? "Week of " : ""}${short(d)}`,
      value: sums.get(day(d)) ?? 0,
    });
  }
  return { unit, bars };
}

function arrows(e: KeyboardEvent, at: number | null, n: number, set: (i: number | null) => void) {
  if (e.key === "Escape") return set(null);
  const next =
    e.key === "ArrowRight"
      ? Math.min(n - 1, (at ?? -1) + 1)
      : e.key === "ArrowLeft"
        ? Math.max(0, (at ?? n) - 1)
        : e.key === "Home"
          ? 0
          : e.key === "End"
            ? n - 1
            : null;
  if (next !== null) {
    e.preventDefault();
    set(next);
  }
}

export function TimeColumns({
  title,
  unit,
  rows,
  empty = "No activity in this period.",
}: {
  title: string;
  unit: string;
  rows: { day: string; value: number }[];
  empty?: string;
}) {
  const [ref, width] = useWidth();
  const [at, setAt] = useState<number | null>(null);
  const { unit: per, bars } = bucket(rows);
  const height = 210;
  const left = 36;
  const bottom = 24;
  const top = 12;
  const marks = ticks(0, Math.max(1, ...bars.map((b) => b.value))).filter(Number.isInteger);
  const max = marks[marks.length - 1] || 1;
  const w = width - 42;
  const slot = (w - left) / Math.max(1, bars.length);
  const y = (v: number) => top + (1 - v / max) * (height - top - bottom);
  const every = Math.ceil(bars.length / Math.max(1, Math.floor((w - left) / 80)));
  const total = bars.reduce((s, b) => s + b.value, 0);
  const shown = at !== null ? bars[at] : null;
  return (
    <div ref={ref} className="min-w-0">
      <Figure
        title={title}
        description={`${unit} per ${per}, ${total} in total.`}
        empty={!bars.length && empty}
        table={{
          head: [per === "day" ? "Day" : per === "week" ? "Week" : "Month", unit],
          rows: bars.map((b) => [b.label, b.value]),
        }}
      >
        <p className="mt-2 min-h-[1.25rem] font-mono text-xs text-lime tabular-nums" aria-live="polite">
          {shown ? `${shown.label}: ${shown.value} ${unit.toLowerCase()}` : ""}
        </p>
        <svg
          width="100%"
          height={height}
          viewBox={`0 0 ${w} ${height}`}
          preserveAspectRatio="none"
          role="img"
          tabIndex={0}
          aria-label={`${title}: column chart of ${unit.toLowerCase()} per ${per}. Use left and right arrow keys to read values.`}
          onKeyDown={(e) => arrows(e, at, bars.length, setAt)}
          onPointerLeave={() => setAt(null)}
          onBlur={() => setAt(null)}
        >
          {marks.map((m) => (
            <g key={m}>
              <line x1={left} x2={w} y1={y(m)} y2={y(m)} stroke="#28313D" strokeDasharray="3 4" />
              <text x={left - 8} y={y(m) + 4} textAnchor="end" fontSize="11" fill="#8793A3" fontFamily="IBM Plex Mono, monospace">
                {m}
              </text>
            </g>
          ))}
          {bars.map((b, i) => {
            const bw = Math.min(26, Math.max(2, slot - 3));
            const x = left + i * slot + (slot - bw) / 2;
            const r = Math.min(4, y(0) - y(b.value), bw / 2);
            return (
              <g key={i} onPointerEnter={() => setAt(i)}>
                <rect x={left + i * slot} y={top} width={slot} height={height - top - bottom} fill="transparent" />
                {b.value > 0 && (
                  <path
                    d={`M${x} ${y(0)}V${y(b.value) + r}Q${x} ${y(b.value)} ${x + r} ${y(b.value)}H${x + bw - r}Q${x + bw} ${y(b.value)} ${x + bw} ${y(b.value) + r}V${y(0)}Z`}
                    fill={at === i ? "#C6F36A" : "#56D6E8"}
                    opacity={at === null || at === i ? 0.9 : 0.4}
                  />
                )}
                {i % every === 0 && (
                  <text
                    x={bars.length > 3 && left + i * slot + slot / 2 > w - 28 ? w : left + i * slot + slot / 2}
                    y={height - 6}
                    textAnchor={bars.length > 3 && i === 0 ? "start" : bars.length > 3 && left + i * slot + slot / 2 > w - 28 ? "end" : "middle"}
                    fontSize="11"
                    fill="#8793A3"
                    fontFamily="IBM Plex Mono, monospace"
                  >
                    {b.label.replace("Week of ", "")}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      </Figure>
    </div>
  );
}

export type Series = { name: string; values: (number | null)[] };

/** Points are placed by real time. A missing value leaves a gap; nothing is interpolated or fitted. */
export function TrendLines({
  title,
  description,
  unit,
  times,
  series,
  domain,
  empty = "No reliable measurements in this period.",
}: {
  title: string;
  description: string;
  unit: string;
  times: string[];
  series: Series[];
  domain?: [number, number];
  empty?: string;
}) {
  const [ref, width] = useWidth();
  const [at, setAt] = useState<number | null>(null);
  const t = times.map((s) => Date.parse(s));
  const all = series.flatMap((s) => s.values.filter((v): v is number => v !== null));
  const marks = domain ? ticks(domain[0], domain[1]) : ticks(Math.min(...all) - 5, Math.max(...all) + 5);
  const lo = marks[0];
  const hi = marks[marks.length - 1];
  const w = width - 42;
  const height = 225;
  const left = 44;
  const right = 12;
  const top = 12;
  const bottom = 24;
  const x = (i: number) =>
    t[t.length - 1] === t[0]
      ? (left + w) / 2
      : left + 4 + ((t[i] - t[0]) / (t[t.length - 1] - t[0])) * (w - left - right - 4);
  const y = (v: number) => top + (1 - (v - lo) / (hi - lo || 1)) * (height - top - bottom);
  const unitSuffix = unit === "%" ? "%" : unit === "degrees" ? "°" : ` ${unit}`;
  const fmt = (v: number | null) =>
    v === null ? "not measured" : `${Math.round(v * 10) / 10}${unit === "%" || unit === "degrees" ? unitSuffix : ` ${unit}`}`;
  const sameDay = times.length > 1 && new Date(t[0]).toDateString() === new Date(t[t.length - 1]).toDateString();
  const label = (i: number) =>
    sameDay ? new Date(t[i]).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" }) : short(new Date(t[i]));
  function near(e: React.PointerEvent<SVGSVGElement>) {
    const box = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * w;
    setAt(t.reduce((best, _, i) => (Math.abs(x(i) - px) < Math.abs(x(best) - px) ? i : best), 0));
  }
  return (
    <div ref={ref} className="min-w-0">
      <Figure
        title={title}
        description={description}
        empty={(!times.length || !all.length) && empty}
        table={{
          head: ["Timestamp", ...series.map((s) => `${s.name} (${unit})`)],
          rows: times.map((s, i) => [
            new Date(s).toLocaleString(),
            ...series.map((r) => (r.values[i] === null ? "Not measured" : Math.round((r.values[i] as number) * 10) / 10)),
          ]),
        }}
      >
        {series.length > 0 && (
          <ul className="mt-2.5 flex flex-wrap gap-4 text-xs text-muted">
            {series.map((s, k) => (
              <li key={s.name} className="flex items-center gap-2">
                <span aria-hidden="true" className="inline-block h-2 w-2 rounded-full" style={{ background: SERIES[k % SERIES.length] }} />
                <span>{s.name}</span>
                {k === 1 && <span className="text-[11px] opacity-70">(square points)</span>}
              </li>
            ))}
          </ul>
        )}
        <p className="mt-1.5 min-h-[1.25rem] font-mono text-xs text-lime tabular-nums" aria-live="polite">
          {at !== null
            ? `${new Date(t[at]).toLocaleString()}: ${series.map((s) => `${s.name} ${fmt(s.values[at])}`).join(" · ")}`
            : ""}
        </p>
        <svg
          width="100%"
          height={height}
          viewBox={`0 0 ${w} ${height}`}
          preserveAspectRatio="none"
          role="img"
          tabIndex={0}
          aria-label={`${title}: line chart in ${unit} over time. Use left and right arrow keys to read values.`}
          onKeyDown={(e) => arrows(e, at, times.length, setAt)}
          onPointerMove={near}
          onPointerLeave={() => setAt(null)}
          onBlur={() => setAt(null)}
        >
          <defs>
            <linearGradient id={`obs-area-${title.replace(/\W/g, "")}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={SERIES[0]} stopOpacity="0.16" />
              <stop offset="100%" stopColor={SERIES[0]} stopOpacity="0.0" />
            </linearGradient>
          </defs>
          {marks.map((m) => (
            <g key={m}>
              <line x1={left} x2={w} y1={y(m)} y2={y(m)} stroke="#28313D" strokeDasharray="3 4" />
              <text x={left - 8} y={y(m) + 4} textAnchor="end" fontSize="11" fill="#8793A3" fontFamily="IBM Plex Mono, monospace">
                {m}
                {unit === "%" ? "%" : unit === "degrees" ? "°" : ""}
              </text>
            </g>
          ))}
          {at !== null && <line x1={x(at)} x2={x(at)} y1={top} y2={height - bottom} stroke="#364152" strokeDasharray="2 2" />}
          {series.map((s, k) => {
            const pathD = s.values
              .map((v, i) => (v === null ? "" : `${i && s.values[i - 1] !== null ? "L" : "M"}${x(i)} ${y(v)}`))
              .join("");
            const color = SERIES[k % SERIES.length];
            return (
              <g key={s.name}>
                <path fill="none" stroke={color} strokeWidth="2.2" strokeLinejoin="round" d={pathD} />
                {s.values.map((v, i) =>
                  v === null ? null : k === 0 ? (
                    <circle key={i} cx={x(i)} cy={y(v)} r={at === i ? 5.5 : 3.5} fill="#090B0F" stroke={color} strokeWidth="2" />
                  ) : (
                    <rect
                      key={i}
                      x={x(i) - (at === i ? 4.5 : 3)}
                      y={y(v) - (at === i ? 4.5 : 3)}
                      width={at === i ? 9 : 6}
                      height={at === i ? 9 : 6}
                      fill="#090B0F"
                      stroke={color}
                      strokeWidth="2"
                    />
                  ),
                )}
              </g>
            );
          })}
          {times.length > 0 && (
            <text
              x={left}
              y={height - 6}
              fontSize="11"
              fill="#8793A3"
              fontFamily="IBM Plex Mono, monospace"
              textAnchor={t.length > 1 && t[0] !== t[t.length - 1] ? "start" : "middle"}
            >
              {label(0)}
            </text>
          )}
          {t[t.length - 1] !== t[0] && (
            <text x={w} y={height - 6} fontSize="11" fill="#8793A3" fontFamily="IBM Plex Mono, monospace" textAnchor="end">
              {label(t.length - 1)}
            </text>
          )}
        </svg>
      </Figure>
    </div>
  );
}
