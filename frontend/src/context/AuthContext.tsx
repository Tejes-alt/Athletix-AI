import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";

export type AuthUser = {
  id: string;
  full_name: string;
  email: string;
  username?: string | null;
  role: "athlete" | "coach" | "admin";
  status: string;
  email_verified: boolean;
  created_at?: string;
};

type AuthCtx = {
  user: AuthUser | null;
  accessToken: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  authFetch: (url: string, init?: RequestInit) => Promise<Response>;
  refreshSession: () => Promise<string | null>;
};

const Ctx = createContext<AuthCtx | null>(null);

function readCookie(name: string): string {
  const m = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return m ? decodeURIComponent(m[1]) : "";
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const inflight = useRef<Promise<string | null> | null>(null);

  const doRefresh = useCallback(async (): Promise<string | null> => {
    const csrf = readCookie("athletix_csrf");
    if (!csrf) {
      setUser(null);
      setAccessToken(null);
      return null;
    }
    const r = await fetch("/api/v1/auth/refresh", {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRF-Token": csrf },
    }).catch(() => null);
    if (!r || !r.ok) {
      setUser(null);
      setAccessToken(null);
      return null;
    }
    const data = await r.json();
    setAccessToken(data.access_token);
    setUser(data.user);
    return data.access_token;
  }, []);

  // Refresh tokens are single-use: concurrent 401s must share one request or reuse detection ends the session.
  const refreshSession = useCallback(() => {
    inflight.current ??= doRefresh().finally(() => { inflight.current = null; });
    return inflight.current;
  }, [doRefresh]);

  useEffect(() => {
    refreshSession().finally(() => setLoading(false));
  }, [refreshSession]);

  const login = useCallback(async (email: string, password: string) => {
    const r = await fetch("/api/v1/auth/login", {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    const body = await r.json().catch(() => null);
    if (!r.ok) throw new Error(typeof body?.detail === "string" ? body.detail : `HTTP ${r.status}`);
    setAccessToken(body.access_token);
    setUser(body.user);
  }, []);

  const logout = useCallback(async () => {
    const revoke = (token: string) => fetch("/api/v1/auth/logout", {
      method: "POST",
      credentials: "include",
      headers: { Authorization: `Bearer ${token}` },
    }).catch(() => null);
    if (accessToken) {
      const r = await revoke(accessToken);
      if (r?.status === 401) { // expired access token: the server session must still be revoked
        const next = await refreshSession();
        if (next) await revoke(next);
      }
    }
    setAccessToken(null);
    setUser(null);
  }, [accessToken, refreshSession]);

  const authFetch = useCallback(
    async (url: string, init: RequestInit = {}) => {
      const headers = new Headers(init.headers);
      if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
      let r = await fetch(url, { ...init, credentials: "include", headers });
      if (r.status === 401 && accessToken) {
        const nextToken = await refreshSession();
        if (nextToken) {
          headers.set("Authorization", `Bearer ${nextToken}`);
          r = await fetch(url, { ...init, credentials: "include", headers });
        }
      }
      return r;
    },
    [accessToken, refreshSession],
  );

  return (
    <Ctx.Provider value={{ user, accessToken, loading, login, logout, authFetch, refreshSession }}>
      {children}
    </Ctx.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
