export class ApiError extends Error {
  status: number;
  detail: string;
  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export async function parseApiError(r: Response): Promise<ApiError> {
  const body = await r.json().catch(() => null);
  const detail =
    typeof body?.detail === "string"
      ? body.detail
      : Array.isArray(body?.detail)
        ? body.detail.map((d: { msg?: string }) => d.msg ?? JSON.stringify(d)).join("; ")
        : r.status === 401
          ? "Please sign in to continue."
          : r.status === 403
            ? "You do not have permission to access this resource."
            : r.status === 404
              ? "The requested resource was not found."
              : r.status === 503
                ? "Service temporarily unavailable. Please try again."
                : `Request failed (HTTP ${r.status})`;
  return new ApiError(r.status, detail);
}

export type FetchFn = (url: string, init?: RequestInit) => Promise<Response>;

export async function apiJson<T>(
  fetcher: FetchFn,
  url: string,
  init: RequestInit = {},
): Promise<T> {
  const r = await fetcher(url, init);
  if (!r.ok) throw await parseApiError(r);
  if (r.status === 204) return undefined as T;
  return (await r.json()) as T;
}

export function jsonInit(method: string, body?: unknown, signal?: AbortSignal): RequestInit {
  return {
    method,
    signal,
    headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  };
}

export function triggerBlobDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
