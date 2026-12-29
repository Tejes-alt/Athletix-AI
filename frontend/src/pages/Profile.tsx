import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Download, LogOut, Shield, Trash2, User } from "lucide-react";
import { Badge, ErrorNote, Loading, PageHeader, ProgressBar, Tabs } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { triggerBlobDownload } from "../services/apiClient";

type SettingsTab = "profile" | "measurements" | "security" | "coaches" | "privacy";

export function Profile() {
  const { user, loading, logout, authFetch } = useAuth();
  const [tab, setTab] = useState<SettingsTab>("profile");
  const [profile, setProfile] = useState<Record<string, any>>({});
  const [profileLoading, setProfileLoading] = useState(false);
  const [savingProfile, setSavingProfile] = useState(false);
  const profileDirtyRef = useRef(false);
  const profileReqRef = useRef(0);
  const [completion, setCompletion] = useState<{ percentage: number; missing_fields: { field: string; label: string }[] } | null>(null);
  const [measurements, setMeasurements] = useState<any[]>([]);
  const [sessions, setSessions] = useState<any[]>([]);
  const [coaches, setCoaches] = useState<any[]>([]);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [mForm, setMForm] = useState({ height: "", weight: "", unit_system: "metric", notes: "" });
  const [pwForm, setPwForm] = useState({ current_password: "", new_password: "", new_password_confirm: "" });

  const [exportsList, setExports] = useState<any[]>([]);
  const [deletePw, setDeletePw] = useState("");
  const [deleteWord, setDeleteWord] = useState("");
  const nav = useNavigate();

  const loadExports = async () => {
    const r = await authFetch("/api/v1/account/exports");
    if (r.ok) setExports(await r.json());
  };

  const exportPending = exportsList.some((x) => x.status === "queued" || x.status === "processing");
  useEffect(() => {
    if (!exportPending) return;
    const timer = setInterval(loadExports, 2000);
    return () => clearInterval(timer);
  }, [exportPending, authFetch]);

  async function requestExport() {
    setError("");
    const r = await authFetch("/api/v1/account/exports", { method: "POST" });
    if (!r.ok) setError("Could not request an export.");
    else loadExports();
  }

  async function downloadExport(id: string) {
    const r = await authFetch(`/api/v1/account/exports/${id}/download`);
    if (!r.ok) {
      setError("Could not download the export.");
      return;
    }
    triggerBlobDownload(await r.blob(), "athletix-account-export.json");
  }

  async function revokeSession(sessionId: string) {
    const r = await authFetch(`/api/v1/auth/sessions/${encodeURIComponent(sessionId)}`, { method: "DELETE" });
    if (r.ok || r.status === 204) {
      setNote("Session revoked.");
      loadAll();
    } else setError("Could not revoke session.");
  }

  async function revokeAllSessions() {
    if (!window.confirm("Sign out of all active sessions?")) return;
    const r = await authFetch("/api/v1/auth/logout-all", { method: "POST" });
    if (r.ok) {
      await logout();
      nav("/login");
    }
  }

  async function deleteAccount(e: FormEvent) {
    e.preventDefault();
    setError("");
    const r = await authFetch("/api/v1/account", {
      method: "DELETE",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ confirmation: deleteWord, password: deletePw }),
    });
    const b = await r.json().catch(() => null);
    if (!r.ok) {
      setError(typeof b?.detail === "string" ? b.detail : "Type DELETE and your password to confirm.");
      return;
    }
    nav("/login", { state: { notice: "Account deletion scheduled. To cancel it, sign in and choose Cancel account deletion." } });
    await logout();
  }

  const updateProfileField = (patch: Record<string, any>) => {
    profileDirtyRef.current = true;
    setProfile((prev) => ({ ...prev, ...patch }));
  };

  async function loadCompletion() {
    const r = await authFetch("/api/v1/athletes/me/completion");
    if (r.ok) setCompletion(await r.json());
  }

  async function loadMeasurements() {
    const r = await authFetch("/api/v1/athletes/me/measurements");
    if (r.ok) {
      const m = await r.json();
      setMeasurements(Array.isArray(m) ? m : []);
    }
  }

  async function loadAll() {
    if (!user) return;
    const reqId = ++profileReqRef.current;
    setError("");
    setProfileLoading(true);
    loadExports();
    try {
      const [pRes, cRes, mRes, sRes, coRes] = await Promise.all([
        authFetch("/api/v1/athletes/me/profile"),
        authFetch("/api/v1/athletes/me/completion"),
        authFetch("/api/v1/athletes/me/measurements"),
        authFetch("/api/v1/auth/sessions"),
        authFetch("/api/v1/athletes/me/coaches"),
      ]);
      if (pRes.ok) {
        const p = await pRes.json();
        if (reqId === profileReqRef.current && !profileDirtyRef.current) {
          setProfile(p ?? {});
        }
      } else {
        const body = await pRes.json().catch(() => null);
        setError(body?.detail ?? `Could not load profile (HTTP ${pRes.status})`);
      }
      if (cRes.ok) setCompletion(await cRes.json());
      if (mRes.ok) {
        const m = await mRes.json();
        setMeasurements(Array.isArray(m) ? m : []);
      }
      if (sRes.ok) {
        const s = await sRes.json();
        setSessions(Array.isArray(s) ? s : []);
      }
      if (coRes.ok) {
        const co = await coRes.json();
        setCoaches(Array.isArray(co) ? co : []);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      if (reqId === profileReqRef.current) setProfileLoading(false);
    }
  }

  useEffect(() => {
    profileDirtyRef.current = false;
    loadAll();
  }, [user?.id]);

  if (loading) return <Loading>Loading account…</Loading>;
  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Account & Security" title="Settings">
          Manage your profile, preferences, security sessions, connected coaches, and data exports.
        </PageHeader>
        <div className="card space-y-4 text-center py-10">
          <p className="text-sm text-muted">
            Account, data retention, security sessions, and preferences require an authenticated session.
          </p>
          <div className="flex flex-wrap justify-center gap-3">
            <Link className="btn-primary" to="/login">Sign in</Link>
            <Link className="btn-secondary" to="/register">Create account</Link>
          </div>
        </div>
      </div>
    );
  }

  async function saveProfile(e: FormEvent) {
    e.preventDefault();
    if (profileLoading || savingProfile) return;
    setError("");
    setNote("");
    setSavingProfile(true);
    try {
      const r = await authFetch("/api/v1/athletes/me", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          full_name: profile.full_name,
          date_of_birth: profile.date_of_birth || undefined,
          country: profile.country || undefined,
          primary_sport: profile.primary_sport || undefined,
          experience_level: profile.experience_level || undefined,
          training_frequency_per_week: profile.training_frequency_per_week ? Number(profile.training_frequency_per_week) : undefined,
          unit_system: profile.unit_system || "metric",
          coach_data_sharing_consent: !!profile.coach_data_sharing_consent,
        }),
      });
      const b = await r.json().catch(() => null);
      if (!r.ok) {
        setError(b?.detail ?? `HTTP ${r.status}`);
        return;
      }
      // Invalidate any earlier in-flight loadAll() profile fetch so it cannot overwrite the saved record.
      profileReqRef.current += 1;
      profileDirtyRef.current = false;
      if (b && typeof b === "object") {
        setProfile(b);
      }
      setNote("Profile saved.");
      await loadCompletion();
    } finally {
      setSavingProfile(false);
    }
  }

  async function addMeasurement(e: FormEvent) {
    e.preventDefault();
    setError("");
    setNote("");
    const r = await authFetch("/api/v1/athletes/me/measurements", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        height: mForm.height ? Number(mForm.height) : null,
        weight: mForm.weight ? Number(mForm.weight) : null,
        unit_system: mForm.unit_system,
        notes: mForm.notes,
      }),
    });
    const b = await r.json().catch(() => null);
    if (!r.ok) setError(b?.detail ?? `HTTP ${r.status}`);
    else {
      setMForm({ height: "", weight: "", unit_system: mForm.unit_system, notes: "" });
      setNote("Measurement recorded.");
      await Promise.all([loadMeasurements(), loadCompletion()]);
    }
  }

  async function changePassword(e: FormEvent) {
    e.preventDefault();
    setError("");
    setNote("");
    const r = await authFetch("/api/v1/auth/change-password", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(pwForm),
    });
    const b = await r.json().catch(() => null);
    if (!r.ok) setError(b?.detail ?? `HTTP ${r.status}`);
    else {
      setPwForm({ current_password: "", new_password: "", new_password_confirm: "" });
      setNote(b?.message ?? "Password changed.");
      loadAll();
    }
  }

  async function respondRel(id: string, action: "accept" | "reject") {
    const r = await authFetch(`/api/v1/relationships/${id}/${action}`, { method: "POST" });
    if (r.ok) {
      setNote(`Invitation ${action}ed.`);
      loadAll();
    }
  }

  async function exportData() {
    const r = await authFetch("/api/v1/account/export");
    if (!r.ok) {
      setError("Could not export account data.");
      return;
    }
    triggerBlobDownload(new Blob([JSON.stringify(await r.json(), null, 2)], { type: "application/json" }), "athletix-account-export.json");
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Account & Security"
        title="Settings"
        actions={
          <button type="button" className="btn-secondary" onClick={logout}>
            <LogOut size={15} aria-hidden="true" />
            Sign out
          </button>
        }
      >
        <span className="inline-flex flex-wrap items-center gap-2 font-mono text-xs">
          <span>{user.email}</span>
          <Badge tone="lime">{user.role}</Badge>
          <Badge tone={user.email_verified ? "cyan" : "warn"}>
            {user.email_verified ? "verified" : "unverified"}
          </Badge>
        </span>
      </PageHeader>

      {error && <ErrorNote>{error}</ErrorNote>}
      {note && (
        <p role="status" className="rounded-card border border-lime/30 bg-lime-soft px-4 py-2.5 text-sm text-lime">
          {note}
        </p>
      )}

      {completion && (
        <section className="card space-y-2.5">
          <div className="flex items-center justify-between text-sm">
            <h2 className="font-display text-base font-semibold">Profile completion</h2>
            <span className="font-mono text-sm font-semibold text-lime tabular-nums">{completion.percentage}%</span>
          </div>
          <ProgressBar value={completion.percentage} tone="lime" label="Profile completion" />
          {completion.missing_fields.length > 0 && (
            <p className="text-xs text-muted">
              Missing: {completion.missing_fields.map((f) => f.label).join(", ")}
            </p>
          )}
        </section>
      )}

      <Tabs<SettingsTab>
        label="Settings sections"
        tabs={[
          ["profile", "Profile & Preferences"],
          ["measurements", "Measurements"],
          ["security", "Security & Sessions"],
          ["coaches", "Coaches & Access"],
          ["privacy", "Privacy & Data"],
        ]}
        value={tab}
        onChange={setTab}
      >
        {tab === "profile" && (
          <form className="card" onSubmit={saveProfile} aria-busy={profileLoading || savingProfile}>
            <fieldset disabled={profileLoading || savingProfile} className="grid gap-4 sm:grid-cols-2 min-w-0 border-0 p-0 m-0">
              <h2 className="flex items-center gap-2 font-display text-lg font-semibold sm:col-span-2">
                <User size={17} className="text-lime" aria-hidden="true" />
                Personal &amp; Athletic Details
              </h2>
              <label className="flex flex-col gap-1 text-xs font-mono uppercase tracking-wider text-muted">
                Full name
                <input type="text" className="obs-input" value={profile.full_name ?? ""} onChange={(e) => updateProfileField({ full_name: e.target.value })} />
              </label>
              <label className="flex flex-col gap-1 text-xs font-mono uppercase tracking-wider text-muted">
                Date of birth
                <input type="date" className="obs-input" value={profile.date_of_birth ?? ""} onChange={(e) => updateProfileField({ date_of_birth: e.target.value })} />
              </label>
              <label className="flex flex-col gap-1 text-xs font-mono uppercase tracking-wider text-muted">
                Country
                <input type="text" className="obs-input" value={profile.country ?? ""} onChange={(e) => updateProfileField({ country: e.target.value })} />
              </label>
              <label className="flex flex-col gap-1 text-xs font-mono uppercase tracking-wider text-muted">
                Primary sport
                <input type="text" className="obs-input" value={profile.primary_sport ?? ""} onChange={(e) => updateProfileField({ primary_sport: e.target.value })} />
              </label>
              <label className="flex flex-col gap-1 text-xs font-mono uppercase tracking-wider text-muted">
                Experience level
                <select className="obs-input" value={profile.experience_level ?? ""} onChange={(e) => updateProfileField({ experience_level: e.target.value })}>
                  <option value="">Select</option>
                  <option value="beginner">Beginner</option>
                  <option value="intermediate">Intermediate</option>
                  <option value="advanced">Advanced</option>
                  <option value="elite">Elite</option>
                </select>
              </label>
              <label className="flex flex-col gap-1 text-xs font-mono uppercase tracking-wider text-muted">
                Training days / week
                <input type="number" min={0} max={21} className="obs-input" value={profile.training_frequency_per_week ?? ""} onChange={(e) => updateProfileField({ training_frequency_per_week: e.target.value })} />
              </label>
              <label className="flex flex-col gap-1 text-xs font-mono uppercase tracking-wider text-muted">
                Unit system
                <select className="obs-input" value={profile.unit_system ?? "metric"} onChange={(e) => updateProfileField({ unit_system: e.target.value })}>
                  <option value="metric">Metric (cm / kg)</option>
                  <option value="imperial">Imperial (in / lb)</option>
                </select>
              </label>
              <label className="flex items-center gap-2.5 text-sm text-ink sm:col-span-2 pt-1">
                <input
                  type="checkbox"
                  className="h-4 w-4 min-h-0 accent-lime"
                  checked={!!profile.coach_data_sharing_consent}
                  onChange={(e) => updateProfileField({ coach_data_sharing_consent: e.target.checked })}
                />
                Allow assigned coaches to access my training profile and assessments.
              </label>
              <div className="sm:col-span-2">
                <button className="btn-primary" type="submit">{savingProfile ? "Saving…" : "Save profile"}</button>
              </div>
            </fieldset>
          </form>
        )}

        {tab === "measurements" && (
          <section className="card space-y-4">
            <h2 className="font-display text-lg font-semibold">Physical Measurements</h2>
            <form className="flex flex-wrap gap-2.5" onSubmit={addMeasurement}>
              <select value={mForm.unit_system} onChange={(e) => setMForm({ ...mForm, unit_system: e.target.value })}>
                <option value="metric">Metric (cm / kg)</option>
                <option value="imperial">Imperial (in / lb)</option>
              </select>
              <input type="number" step="0.1" placeholder={mForm.unit_system === "metric" ? "Height (cm)" : "Height (in)"} value={mForm.height} onChange={(e) => setMForm({ ...mForm, height: e.target.value })} />
              <input type="number" step="0.1" placeholder={mForm.unit_system === "metric" ? "Weight (kg)" : "Weight (lb)"} value={mForm.weight} onChange={(e) => setMForm({ ...mForm, weight: e.target.value })} />
              <button className="btn-primary" type="submit">Add measurement</button>
            </form>
            {measurements.length > 0 && (
              <ul className="divide-y divide-line/80 text-sm">
                {measurements.slice(0, 12).map((m) => (
                  <li key={m.measurement_id} className="flex flex-wrap justify-between gap-2 py-2.5">
                    <span className="font-mono text-ink">
                      {m.height_cm ? `${m.height_cm} cm` : "—"} · {m.weight_kg ? `${m.weight_kg} kg` : "—"}
                      {m.bmi != null ? ` · BMI ${m.bmi}` : ""}
                    </span>
                    <span className="font-mono text-xs text-muted">
                      {m.measured_at ? new Date(m.measured_at).toLocaleDateString() : ""}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {tab === "security" && (
          <div className="space-y-5">
            <section className="card space-y-3">
              <h2 className="flex items-center gap-2 font-display text-lg font-semibold">
                <Shield size={17} className="text-lime" aria-hidden="true" />
                Change Password
              </h2>
              <form className="grid gap-3 sm:grid-cols-3" onSubmit={changePassword}>
                <input type="password" required placeholder="Current password" value={pwForm.current_password} onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })} />
                <input type="password" required minLength={10} placeholder="New password" value={pwForm.new_password} onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })} />
                <input type="password" required minLength={10} placeholder="Confirm new password" value={pwForm.new_password_confirm} onChange={(e) => setPwForm({ ...pwForm, new_password_confirm: e.target.value })} />
                <div className="sm:col-span-3">
                  <button className="btn-primary" type="submit">Update password</button>
                </div>
              </form>
            </section>

            <section className="card space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h2 className="font-display text-lg font-semibold">Active Sessions ({sessions.length})</h2>
                <button type="button" onClick={revokeAllSessions} className="btn-secondary min-h-[2.2rem] text-xs text-danger border-danger/30 hover:bg-danger/10">
                  Sign out everywhere
                </button>
              </div>
              <ul className="divide-y divide-line/80 text-sm">
                {sessions.map((s) => (
                  <li key={s.session_id} className="flex flex-wrap items-center justify-between gap-3 py-2.5">
                    <div>
                      <p className="font-mono text-xs text-ink">{s.user_agent || "Active device"}</p>
                      <p className="font-mono text-[11px] text-muted">{s.ip || ""} · {s.created_at ? new Date(s.created_at).toLocaleString() : ""}</p>
                    </div>
                    <button type="button" onClick={() => revokeSession(s.session_id)} className="btn-secondary min-h-[2rem] px-2.5 text-xs">
                      Revoke
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        )}

        {tab === "coaches" && (
          <section className="card space-y-3">
            <h2 className="font-display text-lg font-semibold">Coaches &amp; Invitations</h2>
            {coaches.length === 0 ? (
              <p className="text-sm text-muted">No connected coaches or pending invitations.</p>
            ) : (
              <ul className="divide-y divide-line/80 text-sm">
                {coaches.map((c) => (
                  <li key={c.relationship_id} className="flex flex-wrap items-center justify-between gap-2 py-3">
                    <span>
                      <strong className="text-ink">{c.coach_name || c.coach_id}</strong> ·{" "}
                      <Badge tone={c.status === "active" ? "lime" : "cyan"}>{c.status}</Badge>
                    </span>
                    {c.status === "invited" && (
                      <div className="flex gap-2">
                        <button className="btn-primary min-h-[2rem] px-3 text-xs" onClick={() => respondRel(c.relationship_id, "accept")}>Accept</button>
                        <button className="btn-secondary min-h-[2rem] px-3 text-xs" onClick={() => respondRel(c.relationship_id, "reject")}>Reject</button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {tab === "privacy" && (
          <div className="space-y-5">
            <section className="card space-y-3">
              <h2 className="font-display text-lg font-semibold">Data Export</h2>
              <p className="text-sm text-muted">Download a structured JSON archive of your account profile, measurements, and recorded activity.</p>
              <div className="flex flex-wrap gap-2.5">
                <button className="btn-primary text-xs" onClick={exportData}>
                  <Download size={14} aria-hidden="true" />
                  Export my data (JSON)
                </button>
                <button className="btn-secondary text-xs" onClick={requestExport}>
                  Request background export file
                </button>
              </div>
              {exportsList.length > 0 && (
                <ul aria-label="Export jobs" className="divide-y divide-line/80 text-sm pt-2">
                  {exportsList.slice(0, 5).map((x) => (
                    <li key={x.export_id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                      <span className="font-mono text-xs text-muted">
                        {x.created_at ? new Date(x.created_at).toLocaleString() : ""} ·{" "}
                        <Badge tone={x.status === "ready" ? "lime" : "cyan"}>{x.status}</Badge>
                      </span>
                      {x.status === "ready" && (
                        <button className="btn-secondary min-h-[2rem] px-3 text-xs" onClick={() => downloadExport(x.export_id)}>
                          Download
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <form className="card space-y-3 border-danger/35 bg-danger/5" onSubmit={deleteAccount}>
              <h2 className="flex items-center gap-2 font-display text-lg font-semibold text-danger">
                <Trash2 size={17} aria-hidden="true" />
                Delete account
              </h2>
              <p className="text-sm text-slate-300">
                Signs you out everywhere. Your data is permanently removed after a grace period; you can cancel until then.
              </p>
              <div className="flex flex-wrap gap-2.5">
                <input
                  type="password"
                  required
                  placeholder="Your password"
                  aria-label="Password to delete account"
                  value={deletePw}
                  onChange={(e) => setDeletePw(e.target.value)}
                />
                <input
                  type="text"
                  required
                  placeholder="Type DELETE"
                  aria-label="Type DELETE to confirm"
                  value={deleteWord}
                  onChange={(e) => setDeleteWord(e.target.value)}
                />
                <button className="btn-secondary border-danger/40 text-danger hover:bg-danger/10" type="submit">
                  Delete my account
                </button>
              </div>
            </form>
          </div>
        )}
      </Tabs>
    </div>
  );
}
