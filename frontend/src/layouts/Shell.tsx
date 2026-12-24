import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { Bell, Menu } from "lucide-react";
import { routes } from "../app/routes";
import { useApi } from "../services/useApi";
import type { Athlete } from "../types/api";

export function Shell() {
  const [open, setOpen] = useState(false);
  const [notes, setNotes] = useState(false);
  const athlete = useApi<Athlete>("/api/v1/athletes/me");
  return (
    <div className="min-h-screen md:flex">
      <nav className={`${open ? "block" : "hidden"} bg-panel p-4 md:block md:w-64 md:shrink-0`}>
        <p className="mb-4 text-xl font-bold">ATHLETIX AI</p>
        {routes.map((r, i) => (
          <div key={r.path}>
            {r.group !== routes[i - 1]?.group && <p className="mt-4 text-sm text-violet">{r.group}</p>}
            <NavLink end to={r.path} onClick={() => setOpen(false)}
              className={({ isActive }) => `flex items-center gap-3 rounded-lg p-2 transition-colors ${isActive ? "bg-cyan/15 text-cyan" : "hover:bg-white/5"}`}>
              <r.icon size={18} /> {r.label}
            </NavLink>
          </div>
        ))}
      </nav>
      <div className="min-w-0 flex-1">
        <header className="flex items-center gap-4 border-b border-white/10 p-4">
          <button className="md:hidden" aria-label="Toggle navigation" onClick={() => setOpen(!open)}><Menu /></button>
          <span className="ml-auto">{athlete.data?.display_name ?? (athlete.error ? "Profile unavailable" : "Loading…")}</span>
          <button aria-label="Notifications" aria-expanded={notes} onClick={() => setNotes(!notes)}><Bell /></button>
        </header>
        {notes && <p className="border-b border-white/10 p-4 text-right">No notifications yet.</p>}
        <main className="p-6 md:p-10"><Outlet /></main>
      </div>
    </div>
  );
}
