import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import {
  Bell,
  ChevronDown,
  ChevronRight,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  User as UserIcon,
  X,
} from "lucide-react";
import { live, primaryNav, routes, secondaryGroups } from "../app/routes";
import { useAuth } from "../context/AuthContext";
import { useApi } from "../services/useApi";
import { Loading, PageBoundary } from "../components/ui";
import type { Athlete, Health } from "../types/api";

type NotificationItem = {
  notification_id: string;
  title: string;
  message: string;
  read?: boolean;
  created_at: string;
};

function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "AT";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function Shell() {
  const [open, setOpen] = useState(false);
  const [slim, setSlim] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);

  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { user, logout, authFetch } = useAuth();
  const athlete = useApi<Athlete>("/api/v1/athletes/me");
  const health = useApi<Health>("/health");

  const resolvedPath = pathname === "/settings" ? "/profile" : pathname === "/training/plan" ? "/training/plans" : pathname;
  const page = routes.find((r) => r.path === resolvedPath);
  const main = useRef<HTMLElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const shown = useRef(pathname);

  // Sync browser title
  useEffect(() => {
    const label = page?.label ?? (pathname.startsWith("/training/session/") ? "Active Workout" : "Page not found");
    document.title = `${label} · Athletix AI`;
  }, [page, pathname]);

  // Expand secondary group automatically when visiting one of its routes
  useEffect(() => {
    if (page && !page.primary) setMoreOpen(true);
  }, [page]);

  // Focus & scroll on route navigation
  useEffect(() => {
    if (shown.current === pathname) return;
    shown.current = pathname;
    setOpen(false);
    setNotifOpen(false);
    setProfileOpen(false);
    setSearchOpen(false);
    window.scrollTo(0, 0);
    main.current?.focus({ preventScroll: true });
  }, [pathname]);

  // Ctrl+K / Cmd+K quick search shortcut
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setSearchOpen((v) => !v);
        setSearchQuery("");
      } else if (e.key === "Escape") {
        setSearchOpen(false);
        setNotifOpen(false);
        setProfileOpen(false);
        if (open) {
          setOpen(false);
          toggle.current?.focus();
        }
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  // Load notifications when signed in
  useEffect(() => {
    if (!user) {
      setNotifications([]);
      return;
    }
    authFetch("/api/v1/evolution/notifications")
      .then((r) => (r.ok ? r.json() : { items: [] }))
      .then((d) => setNotifications(Array.isArray(d?.items) ? d.items : []))
      .catch(() => setNotifications([]));
  }, [user, authFetch, pathname]);

  const markRead = async (id: string) => {
    setNotifications((prev) => prev.map((n) => (n.notification_id === id ? { ...n, read: true } : n)));
    await authFetch(`/api/v1/evolution/notifications/${encodeURIComponent(id)}/read`, { method: "POST" }).catch(() => null);
  };

  const unreadCount = notifications.filter((n) => !n.read).length;

  const visibleRoutes = useMemo(
    () =>
      routes.filter((r) => {
        if (!r.roles) return true;
        if (!user) return false;
        return r.roles.includes(user.role);
      }),
    [user],
  );

  const filteredSearch = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return visibleRoutes.slice(0, 12);
    return visibleRoutes.filter(
      (r) => r.label.toLowerCase().includes(q) || r.group.toLowerCase().includes(q) || r.path.toLowerCase().includes(q),
    );
  }, [searchQuery, visibleRoutes]);

  const displayName = user?.full_name ?? athlete.data?.display_name ?? (athlete.error ? "Guest" : "Loading…");
  const displayRole = user ? user.role.charAt(0).toUpperCase() + user.role.slice(1) : athlete.data?.mode === "development" ? "Development" : "Not signed in";

  const systemStatus: "online" | "degraded" | "offline" = health.error
    ? "offline"
    : health.data?.overall === "healthy" || health.data?.status === "ok"
      ? "online"
      : health.data
        ? "degraded"
        : "online";

  const hide = slim ? "md:sr-only" : "";

  const handleLogout = async () => {
    await logout();
    setProfileOpen(false);
    navigate("/login");
  };

  return (
    <div className="min-h-svh bg-obsidian text-ink md:flex">
      <a
        href="#main"
        className="sr-only rounded-md bg-lime px-4 py-2 font-semibold text-obsidian focus:not-sr-only focus:absolute focus:left-2 focus:top-16 focus:z-50"
      >
        Skip to content
      </a>

      {/* Mobile backdrop */}
      {open && (
        <div
          aria-hidden="true"
          className="fade-group fixed inset-0 z-30 bg-black/70 backdrop-blur-sm md:hidden"
          onClick={() => setOpen(false)}
        />
      )}

      {/* Sidebar Navigation */}
      <nav
        id="nav"
        aria-label="Main"
        className={`${
          open ? "translate-x-0" : "-translate-x-full md:translate-x-0"
        } fixed inset-y-0 left-0 z-40 flex w-[16.5rem] shrink-0 flex-col border-r border-line/60 bg-[#0B0E14] transition-transform duration-200 ease-out md:sticky md:top-0 md:h-svh ${
          slim ? "md:w-[4.75rem]" : "md:w-[15.75rem]"
        }`}
      >
        {/* Brand mark matching approved Figma */}
        <div className="flex h-[4.5rem] items-center justify-between border-b border-line/60 px-4">
          <Link to="/" className="flex items-center gap-3 overflow-hidden" onClick={() => setOpen(false)}>
            <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-lime text-obsidian">
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M5 19 11.5 5 18 19" />
                <path d="M8.5 14h6.5" />
              </svg>
            </span>
            <span className={`min-w-0 leading-tight ${hide}`}>
              <span className="block font-display text-[15px] font-bold tracking-[0.04em] text-ink">
                ATHLETIX <span className="text-lime">AI</span>
              </span>
              <span className="block font-mono text-[9.5px] uppercase tracking-[0.2em] text-muted">
                Performance OS
              </span>
            </span>
          </Link>
          <button
            type="button"
            className="inline-flex min-h-0 h-8 w-8 items-center justify-center rounded-md text-muted hover:bg-elevated hover:text-ink md:hidden"
            aria-label="Close navigation"
            onClick={() => setOpen(false)}
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        {/* Scrollable nav items */}
        <div className="flex-1 overflow-y-auto px-3 py-4">
          <p className={`mb-2 px-2.5 font-mono text-[10px] font-medium uppercase tracking-[0.18em] text-muted/80 ${hide}`}>
            Workspace
          </p>
          <div className="space-y-0.5">
            {primaryNav.map((r) => (
              <NavLink
                key={r.path}
                end={r.path === "/"}
                to={r.path}
                title={r.label}
                onClick={() => setOpen(false)}
                className={({ isActive }) => {
                  const active = isActive || (r.path === "/profile" && pathname === "/settings");
                  return `group flex min-h-[2.5rem] items-center gap-3 rounded-lg border px-2.5 text-[13.5px] font-medium transition-all ${
                    active
                      ? "border-lime/25 bg-lime-soft text-lime"
                      : "border-transparent text-muted hover:bg-elevated hover:text-ink"
                  }`;
                }}
              >
                <r.icon size={16} strokeWidth={1.85} className="shrink-0" aria-hidden="true" />
                <span className={`truncate ${hide}`}>{r.label}</span>
                {!live.includes(r.path) && <span className={`ml-auto text-[10px] text-muted ${hide}`}>Soon</span>}
              </NavLink>
            ))}
          </div>

          {/* Collapsible secondary tooling groups (preserves 100% of existing routes) */}
          <div className="mt-5 border-t border-line/60 pt-3">
            <button
              type="button"
              onClick={() => setMoreOpen((v) => !v)}
              className={`flex min-h-[2.25rem] w-full items-center justify-between rounded-lg px-2.5 font-mono text-[10px] font-medium uppercase tracking-[0.16em] text-muted hover:bg-elevated hover:text-ink ${
                slim ? "md:justify-center" : ""
              }`}
              aria-expanded={moreOpen}
              title="Lab, Training & System Tools"
            >
              <span className={hide}>More Tools</span>
              {moreOpen ? <ChevronDown size={14} aria-hidden="true" /> : <ChevronRight size={14} aria-hidden="true" />}
            </button>

            {moreOpen && (
              <div className="mt-1 space-y-3">
                {secondaryGroups.map((groupName) => {
                  const items = visibleRoutes.filter((r) => r.group === groupName && !r.primary);
                  if (!items.length) return null;
                  return (
                    <div key={groupName}>
                      <p className={`mb-1 px-2.5 font-mono text-[9.5px] uppercase tracking-[0.16em] text-muted/60 ${hide}`}>
                        {groupName}
                      </p>
                      <div className="space-y-0.5">
                        {items.map((r) => (
                          <NavLink
                            key={r.path}
                            end
                            to={r.path}
                            title={r.label}
                            onClick={() => setOpen(false)}
                            className={({ isActive }) =>
                              `flex min-h-[2.25rem] items-center gap-2.5 rounded-lg border px-2.5 text-[12.5px] transition-colors ${
                                isActive
                                  ? "border-lime/20 bg-lime-soft/70 text-lime"
                                  : "border-transparent text-muted hover:bg-elevated hover:text-ink"
                              }`
                            }
                          >
                            <r.icon size={14} strokeWidth={1.8} className="shrink-0" aria-hidden="true" />
                            <span className={`truncate ${hide}`}>{r.label}</span>
                          </NavLink>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Workspace badge & Collapse sidebar control */}
        <div className="border-t border-line/60 p-3 space-y-2">
          <div className={`rounded-xl border border-line bg-surface/90 p-3 ${slim ? "md:hidden" : ""}`}>
            <p className="flex items-center gap-1.5 font-mono text-[10px] font-medium uppercase tracking-[0.14em] text-lime">
              <span className="h-1.5 w-1.5 rounded-full bg-lime" aria-hidden="true" />
              {user ? "Active Workspace" : "Development Mode"}
            </p>
            <p className="mt-1 text-xs leading-snug text-muted">Obsidian Performance System</p>
          </div>
          <button
            type="button"
            className="hidden min-h-[2.5rem] w-full items-center justify-center gap-2 rounded-lg px-2.5 text-xs font-medium text-muted transition-colors hover:bg-elevated hover:text-ink md:flex"
            aria-label="Collapse sidebar"
            aria-pressed={slim}
            onClick={() => setSlim((v) => !v)}
          >
            {slim ? <PanelLeftOpen size={16} aria-hidden="true" /> : <PanelLeftClose size={16} aria-hidden="true" />}
            <span className={hide}>Collapse sidebar</span>
          </button>
        </div>
      </nav>

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Bar */}
        <header className="sticky top-0 z-20 flex h-[4.5rem] items-center gap-3 border-b border-line bg-obsidian/90 px-4 backdrop-blur-md md:px-7">
          <button
            ref={toggle}
            type="button"
            className="-ml-1 inline-flex min-h-[2.5rem] w-10 items-center justify-center rounded-lg border border-line bg-surface text-ink md:hidden"
            aria-label="Toggle navigation"
            aria-controls="nav"
            aria-expanded={open}
            onClick={() => setOpen((v) => !v)}
          >
            {open ? <X size={18} aria-hidden="true" /> : <Menu size={18} aria-hidden="true" />}
          </button>

          {/* Breadcrumb */}
          <div className="flex min-w-0 items-center gap-2 text-sm">
            <span className="hidden text-muted sm:inline">{page?.group ?? "Workspace"}</span>
            <ChevronRight size={14} className="hidden text-muted/60 sm:inline" aria-hidden="true" />
            <span className="truncate font-medium text-ink">
              {page?.label ?? (pathname.startsWith("/training/session/") ? "Active Workout" : "Page not found")}
            </span>
          </div>

          <div className="ml-auto flex items-center gap-2.5">
            {/* Global Search Trigger */}
            <button
              type="button"
              onClick={() => {
                setSearchOpen(true);
                setSearchQuery("");
              }}
              aria-label="Search pages and actions"
              className="inline-flex min-h-[2.35rem] items-center gap-2 rounded-full border border-line bg-surface px-3 text-xs text-muted transition-colors hover:border-edge hover:text-ink"
            >
              <Search size={14} aria-hidden="true" />
              <span className="hidden lg:inline">Search…</span>
              <kbd className="hidden rounded border border-line bg-obsidian px-1.5 py-0.5 font-mono text-[10px] text-muted lg:inline">
                ⌘K
              </kbd>
            </button>

            {/* System Online Status Pill (live /health data) */}
            <Link
              to="/usage"
              title="View system status and telemetry"
              className="hidden min-h-[2.35rem] items-center gap-2 rounded-full border border-line bg-surface px-3.5 font-mono text-[11px] uppercase tracking-[0.12em] text-muted transition-colors hover:border-edge sm:inline-flex"
            >
              <span
                aria-hidden="true"
                className={`h-1.5 w-1.5 rounded-full ${
                  systemStatus === "online" ? "bg-lime" : systemStatus === "degraded" ? "bg-warn" : "bg-danger"
                }`}
              />
              <span>
                {systemStatus === "online" ? "System Online" : systemStatus === "degraded" ? "Degraded" : "Offline"}
              </span>
            </Link>

            {/* Notifications */}
            <div className="relative">
              <button
                type="button"
                aria-label="Notifications"
                aria-expanded={notifOpen}
                onClick={() => {
                  setNotifOpen((v) => !v);
                  setProfileOpen(false);
                }}
                className="relative inline-flex min-h-[2.35rem] w-9 items-center justify-center rounded-lg border border-line bg-surface text-muted transition-colors hover:border-edge hover:text-ink"
              >
                <Bell size={16} aria-hidden="true" />
                {unreadCount > 0 && (
                  <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-lime" aria-label={`${unreadCount} unread`} />
                )}
              </button>

              {notifOpen && (
                <div
                  role="dialog"
                  aria-label="Notifications"
                  className="absolute right-0 mt-2 w-80 max-w-[90vw] rounded-card border border-line bg-surface p-3 shadow-lift z-30"
                >
                  <div className="mb-2 flex items-center justify-between border-b border-line pb-2">
                    <p className="font-display text-sm font-semibold text-ink">Notifications</p>
                    <span className="font-mono text-[11px] text-muted">{unreadCount} unread</span>
                  </div>
                  {!user ? (
                    <p className="py-4 text-center text-xs text-muted">
                      <Link to="/login" className="link" onClick={() => setNotifOpen(false)}>Sign in</Link> to view your performance alerts.
                    </p>
                  ) : notifications.length === 0 ? (
                    <p className="py-4 text-center text-xs text-muted">No notifications right now.</p>
                  ) : (
                    <ul className="max-h-64 space-y-1.5 overflow-y-auto">
                      {notifications.slice(0, 8).map((n) => (
                        <li
                          key={n.notification_id}
                          className={`rounded-lg border p-2.5 text-xs ${
                            n.read ? "border-line/50 bg-obsidian/40 text-muted" : "border-lime/25 bg-lime-soft/50 text-ink"
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <p className="font-medium">{n.title}</p>
                            {!n.read && (
                              <button
                                type="button"
                                onClick={() => markRead(n.notification_id)}
                                className="min-h-0 text-[10px] font-mono text-lime hover:underline"
                              >
                                Mark read
                              </button>
                            )}
                          </div>
                          <p className="mt-1 text-muted">{n.message}</p>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </div>

            {/* User Profile & Role Control */}
            <div className="relative">
              <button
                type="button"
                aria-expanded={profileOpen}
                onClick={() => {
                  setProfileOpen((v) => !v);
                  setNotifOpen(false);
                }}
                className="flex min-h-[2.35rem] items-center gap-2.5 rounded-full py-1 pl-1 pr-2.5 transition-colors hover:bg-surface"
              >
                <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-lime/35 bg-lime-soft font-mono text-xs font-semibold text-lime">
                  {initials(displayName)}
                </span>
                <span className="hidden text-left leading-tight md:block">
                  <span className="block max-w-[10rem] truncate text-xs font-semibold text-ink">{displayName}</span>
                  <span className="block text-[11px] text-muted">{displayRole}</span>
                </span>
                <ChevronDown size={13} className="hidden text-muted md:block" aria-hidden="true" />
              </button>

              {profileOpen && (
                <div
                  role="menu"
                  className="absolute right-0 mt-2 w-56 rounded-card border border-line bg-surface p-1.5 shadow-lift z-30"
                >
                  <div className="border-b border-line px-3 py-2">
                    <p className="truncate text-xs font-semibold text-ink">{displayName}</p>
                    <p className="truncate font-mono text-[11px] text-muted">{user?.email ?? displayRole}</p>
                  </div>
                  <div className="py-1">
                    <Link
                      to="/profile"
                      role="menuitem"
                      onClick={() => setProfileOpen(false)}
                      className="flex min-h-[2.25rem] items-center gap-2.5 rounded-lg px-3 text-xs text-ink hover:bg-elevated"
                    >
                      <Settings size={14} className="text-muted" aria-hidden="true" />
                      Settings &amp; Profile
                    </Link>
                    {!user ? (
                      <Link
                        to="/login"
                        role="menuitem"
                        onClick={() => setProfileOpen(false)}
                        className="flex min-h-[2.25rem] items-center gap-2.5 rounded-lg px-3 text-xs text-lime hover:bg-elevated"
                      >
                        <UserIcon size={14} aria-hidden="true" />
                        Sign in
                      </Link>
                    ) : (
                      <button
                        type="button"
                        role="menuitem"
                        onClick={handleLogout}
                        className="flex min-h-[2.25rem] w-full items-center gap-2.5 rounded-lg px-3 text-left text-xs text-danger hover:bg-danger/10"
                      >
                        <LogOut size={14} aria-hidden="true" />
                        Sign out
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Main Content Viewport */}
        <main
          id="main"
          ref={main}
          tabIndex={-1}
          className="mx-auto w-full max-w-[1380px] flex-1 p-4 focus:outline-none md:p-7 lg:p-8"
        >
          <PageBoundary key={pathname}>
            <Suspense fallback={<Loading>Loading workspace…</Loading>}>
              <AnimatePresence mode="wait">
                <motion.div
                  key={pathname}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -4 }}
                  transition={{ duration: 0.16, ease: [0.22, 1, 0.36, 1] }}
                >
                  <Outlet />
                </motion.div>
              </AnimatePresence>
            </Suspense>
          </PageBoundary>
        </main>
      </div>

      {/* Global Search / Command Modal (⌘K) */}
      <AnimatePresence>
        {searchOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-start justify-center bg-black/75 px-4 pt-20 backdrop-blur-sm"
            onClick={() => setSearchOpen(false)}
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.98, y: -8 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.98, y: -8 }}
              transition={{ duration: 0.14 }}
              role="dialog"
              aria-label="Global search"
              className="w-full max-w-lg overflow-hidden rounded-panel border border-line bg-surface shadow-lift"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center gap-3 border-b border-line px-4 py-3">
                <Search size={16} className="text-muted" aria-hidden="true" />
                <input
                  autoFocus
                  type="search"
                  placeholder="Jump to a page, tool, or analysis workflow…"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="min-h-0 flex-1 border-0 bg-transparent px-0 text-sm text-ink focus:ring-0"
                />
                <button
                  type="button"
                  onClick={() => setSearchOpen(false)}
                  className="min-h-0 rounded border border-line px-1.5 py-0.5 font-mono text-[10px] text-muted hover:text-ink"
                >
                  ESC
                </button>
              </div>
              <ul className="max-h-80 overflow-y-auto p-2">
                {filteredSearch.length === 0 ? (
                  <li className="px-3 py-6 text-center text-xs text-muted">No matching pages found.</li>
                ) : (
                  filteredSearch.map((item) => (
                    <li key={item.path}>
                      <button
                        type="button"
                        onClick={() => {
                          navigate(item.path);
                          setSearchOpen(false);
                        }}
                        className="flex min-h-[2.5rem] w-full items-center justify-between gap-3 rounded-lg px-3 text-left text-sm text-ink transition-colors hover:bg-elevated"
                      >
                        <span className="flex items-center gap-2.5">
                          <item.icon size={15} className="text-lime" aria-hidden="true" />
                          <span>{item.label}</span>
                        </span>
                        <span className="font-mono text-[10px] uppercase tracking-wider text-muted">{item.group}</span>
                      </button>
                    </li>
                  ))
                )}
              </ul>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
