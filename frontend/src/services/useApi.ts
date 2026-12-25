import { useEffect, useState } from "react";

type State<T> = { url: string; data?: T; error?: string };

/** data keeps the previous response while a new URL loads; error always belongs to the current URL. */
export function useApi<T>(url: string) {
  const [state, setState] = useState<State<T>>({ url: "" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const c = new AbortController();
    fetch(url, { signal: c.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then((data: T) => setState({ url, data }))
      .catch((e: Error) => e.name !== "AbortError" && setState({ url, error: e.message }));
    return () => c.abort();
  }, [url, attempt]);
  const current = state.url === url;
  const reload = () => { setState({ url: "" }); setAttempt((n) => n + 1); };
  return { data: state.data, error: current ? state.error : undefined, loading: !current, reload };
}
