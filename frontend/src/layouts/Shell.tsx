import { Suspense, useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { Menu, PanelLeft, X } from "lucide-react";
import { live, routes } from "../app/routes";
import { useApi } from "../services/useApi";
import { Loading, PageBoundary } from "../components/ui";
import type { Athlete } from "../types/api";

export function Shell() {
  const [open, setOpen] = useState(false);
  const [slim, setSlim] = useState(false);
  const { pathname } = useLocation();
  const athlete = useApi<Athlete>("/api/v1/athletes/me");
  const page = routes.find((r) => r.path === pathname);
  const hide = slim ? "md:sr-only" : "";
  const main = useRef<HTMLElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const shown = useRef(pathname);
  useEffect(() => { document.title = `${page?.label ?? "Page not found"} · Athletix AI`; }, [page]);
  useEffect(() => {
    if (shown.current === pathname) return;
    shown.current = pathname; setOpen(false); window.scrollTo(0, 0); main.current?.focus({ preventScroll: true });
  }, [pathname]);
  return (
    <div className="min-h-screen md:flex" onKeyDown={(e) => { if (e.key === "Escape" && open) { setOpen(false); toggle.current?.focus(); } }}>
      <a href="#main" className="sr-only rounded-md bg-cyan px-4 py-2 font-bold text-night focus:not-sr-only focus:absolute focus:left-2 focus:top-16 focus:z-20">Skip to content</a>
      <nav id="nav" aria-label="Main" className={`${open ? "block" : "hidden"} fixed inset-x-0 bottom-0 top-[3.75rem] z-10 shrink-0 overflow-y-auto border-r border-line bg-panel p-3 md:sticky md:top-0 md:block md:h-screen ${slim ? "md:w-[4.5rem]" : "md:w-64"}`}>
        <p className="flex items-center gap-2 px-2 py-2 font-display text-2xl font-semibold tracking-wide">
          <svg viewBox="0 0 24 24" className="h-6 w-6 shrink-0 stroke-cyan" fill="none" strokeWidth="2" aria-hidden="true"><path d="M4 21 10 12 8 5M10 12l7 3 3 6" /><circle cx="10" cy="12" r="2" /></svg>
          <span className={hide}>Athletix AI</span>
        </p>
        {routes.map((r, i) => (
          <div key={r.path}>
            {r.group !== routes[i - 1]?.group && <p className={`mt-4 px-2 text-sm text-muted ${hide}`}>{r.group}</p>}
            <NavLink end to={r.path} title={r.label} onClick={() => setOpen(false)}
              className={({ isActive }) => `flex min-h-[2.75rem] items-center gap-3 rounded-r-md border-l-2 px-2 transition-colors ${isActive ? "border-cyan bg-raised text-cyan" : "border-transparent hover:bg-raised"}`}>
              <r.icon size={18} className="shrink-0" aria-hidden />
              <span className={hide}>{r.label}</span>
              {!live.includes(r.path) && <span className={`ml-auto text-xs text-muted ${hide}`}>Soon</span>}
            </NavLink>
          </div>
        ))}
      </nav>
      <div className="min-w-0 flex-1">
        <header className="flex items-center gap-3 border-b border-line px-4 py-2">
          <button ref={toggle} type="button" className="-ml-2 w-11 md:hidden" aria-label="Toggle navigation" aria-controls="nav" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? <X className="mx-auto" aria-hidden /> : <Menu className="mx-auto" aria-hidden />}</button>
          <button type="button" className="-ml-2 hidden w-11 md:block" aria-label="Collapse sidebar" aria-pressed={slim} onClick={() => setSlim(!slim)}><PanelLeft size={20} className="mx-auto" aria-hidden /></button>
          <span className="text-muted">{page?.label ?? "Page not found"}</span>
          <span className="ml-auto text-right text-sm">{athlete.data?.display_name ?? (athlete.error ? "Profile unavailable" : "Loading…")}</span>
        </header>
        <main id="main" ref={main} tabIndex={-1} className="mx-auto max-w-7xl p-4 focus:outline-none md:p-8"><PageBoundary key={pathname}><Suspense fallback={<Loading>Loading page…</Loading>}><Outlet /></Suspense></PageBoundary></main>
      </div>
    </div>
  );
}
