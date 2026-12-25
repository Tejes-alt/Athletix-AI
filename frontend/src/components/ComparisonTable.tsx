import { words } from "./lab/api";

export type Side = { assessment_id?: string; created_at: string; confidence?: number | null; positives?: string[]; concerns?: string[] };
export type Comparison = { comparable: boolean; reasons: string[]; cautions: string[];
  angles: { name: string; earlier: number | null; later: number | null; change: number | null }[]; earlier: Side; later: Side };

const show = (n: number | null) => (n == null ? "Not measured" : `${Math.round(n * 10) / 10}°`);
const delta = (n: number | null) => (n == null ? "Unavailable" : `${n > 0 ? "+" : ""}${n}°`);
const stamp = (s: string) => new Date(s).toLocaleDateString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

/** Measured differences from the backend. A difference is not a verdict. */
export function ComparisonTable({ result, name = "Joint angle comparison" }: { result: Comparison; name?: string }) {
  return (
    <div className="space-y-3">
      {!result.comparable && <p className="text-amber-200">These cannot be compared: {result.reasons.join(", ")}.</p>}
      {result.cautions.length > 0 && <ul aria-label="Cautions" className="list-disc pl-5 text-sm text-muted">{result.cautions.map((c) => <li key={c}>{c}</li>)}</ul>}
      {result.comparable && result.angles.length > 0 && <div className="overflow-x-auto" tabIndex={0} role="region" aria-label={name}>
        <table className="w-full tabular-nums"><caption className="sr-only">Joint angles in degrees, {stamp(result.earlier.created_at)} against {stamp(result.later.created_at)}, later minus earlier.</caption>
          <thead><tr><th scope="col">Joint angle</th><th scope="col">Earlier<span className="block font-normal">{stamp(result.earlier.created_at)}</span></th>
            <th scope="col">Later<span className="block font-normal">{stamp(result.later.created_at)}</span></th><th scope="col">Difference</th></tr></thead>
          <tbody>{result.angles.map((r) => <tr key={r.name}><th scope="row" className="capitalize text-slate-100">{words(r.name)}</th><td>{show(r.earlier)}</td><td>{show(r.later)}</td><td>{delta(r.change)}</td></tr>)}</tbody>
        </table></div>}
    </div>
  );
}
