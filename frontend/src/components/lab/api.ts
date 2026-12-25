export type Assessment = { assessment_id: string; created_at: string; status: string; confidence: number; saved: boolean; sport?: string; technique?: string;
  annotated_image?: string | null; landmarks?: Record<string, { detected: boolean; visibility?: number }>; angles?: Record<string, number | null>;
  image?: { warnings?: string[]; width?: number; height?: number }; positives?: string[]; concerns?: string[]; next_steps?: string[]; limitations?: string[] };
export const words = (s = "") => s.replace(/_/g, " ");
export const when = (s: string) => new Date(s).toLocaleString();
export const percent = (n?: number) => (typeof n === "number" ? `${Math.round(n * 100)}%` : "Not reported");
export const primary = "btn-primary";
export const secondary = "btn-secondary";
export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`/api/v1/analysis/${path}`, init).catch((e: Error) => { throw e.name === "AbortError" ? e : new Error("The server cannot be reached. Check that the backend is running."); });
  if (r.status === 204) return undefined as T;
  const body = await r.json().catch(() => null);
  if (!r.ok || body === null) throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${r.status})`);
  return body as T;
}
