import { useEffect, useState } from "react";

export function useApi<T>(url: string) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();
  useEffect(() => {
    const c = new AbortController();
    fetch(url, { signal: c.signal })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then(setData)
      .catch((e: Error) => e.name !== "AbortError" && setError(e.message));
    return () => c.abort();
  }, [url]);
  return { data, error, loading: !data && !error };
}
