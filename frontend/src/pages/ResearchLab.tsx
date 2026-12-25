import { useEffect, useMemo, useState } from "react";
import { Calculator, ChevronRight, Download, FlaskConical, Plus, Sparkles, Upload } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { triggerBlobDownload } from "../services/apiClient";
import { AuthGate, Badge, Empty, ErrorNote, Loading, PageHeader, Tabs } from "../components/ui";

type Project = { project_id: string; title: string; research_question: string; status: string; domain: string };
type Hypothesis = { hypothesis_id: string; title: string; null_hypothesis: string; alternative_hypothesis: string; status: string };
type Experiment = { experiment_id: string; name: string; study_design: string; status: string; protocol_version: number; protocol_frozen: boolean };
type Dataset = { dataset_id: string; name: string; source: string; quality: { row_count: number; duplicate_rows: number; quality_score: number } };
type AssistantResponse = {
  response: string;
  suggestions?: string[];
  potential_confounders?: string[];
  limitations?: string[];
  citations?: string[];
  generation_mode?: string;
};

type Analysis = {
  analysis_id: string;
  method: string;
  result: {
    status: string;
    sample_size?: number;
    statistic?: number;
    p_value?: number;
    raw_p_value?: number;
    adjusted_p_value?: number | null;
    significant_after_correction?: boolean;
    warnings?: string[];
    effect_size?: number;
    dataset_checksum_sha256?: string;
  };
};
type Finding = { finding_id: string; title?: string; description?: string; summary?: string; evidence_type?: string; created_at?: string };

type TabId = "overview" | "hypotheses" | "datasets" | "statistics" | "assistant";

export function ResearchLab() {
  const { authFetch, user } = useAuth();
  const [projects, setProjects] = useState<Project[]>([]);
  const [activeId, setActiveId] = useState<string>("");
  const [hyps, setHyps] = useState<Hypothesis[]>([]);
  const [exps, setExps] = useState<Experiment[]>([]);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [analyses, setAnalyses] = useState<Analysis[]>([]);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [powerRes, setPowerRes] = useState<Record<string, unknown> | null>(null);
  const [assistantOut, setAssistantOut] = useState<AssistantResponse | null>(null);
  const [assistantBusy, setAssistantBusy] = useState(false);
  const [tab, setTab] = useState<TabId>("overview");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [msg, setMsg] = useState("");

  const [newProj, setNewProj] = useState({ title: "", research_question: "" });
  const [newHyp, setNewHyp] = useState({
    title: "",
    null_hypothesis: "",
    alternative_hypothesis: "",
    independent_variable: "training_plan",
    dependent_variable: "squat_1rm_kg",
  });
  const [newExp, setNewExp] = useState({
    name: "",
    study_design: "pre_post",
    duration_weeks: 4,
    sample_size_target: 10,
    intervention: "",
    control_condition: "",
  });
  const [newFinding, setNewFinding] = useState({ title: "", description: "" });
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvName, setCsvName] = useState("");
  const [consentPlatformImport, setConsentPlatformImport] = useState(false);
  const [anaForm, setAnaForm] = useState({
    dataset_id: "",
    method: "paired_ttest",
    x_column: "pre",
    y_column: "post",
    group_column: "",
    alpha: 0.05,
    correction: "none",
  });
  const [powerForm, setPowerForm] = useState({ design: "paired_ttest", effect_size_d: 0.5, alpha: 0.05, power: 0.8 });
  const [prompt, setPrompt] = useState("");
  const [selectedAnalysisId, setSelectedAnalysisId] = useState("");

  const loadProjects = async () => {
    setLoading(true);
    try {
      const r = await authFetch("/api/v1/research/projects");
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const list: Project[] = (await r.json()).items || [];
      setProjects(list);
      if (!activeId && list[0]) setActiveId(list[0].project_id);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load projects");
    } finally {
      setLoading(false);
    }
  };

  const loadProjectDetails = async (pid: string) => {
    if (!pid) return;
    const [hR, eR, dR, aR, fR] = await Promise.all([
      authFetch(`/api/v1/research/hypotheses?project_id=${pid}`),
      authFetch(`/api/v1/research/experiments?project_id=${pid}`),
      authFetch(`/api/v1/research/datasets?project_id=${pid}`),
      authFetch(`/api/v1/research/analyses?project_id=${pid}`),
      authFetch(`/api/v1/research/findings?project_id=${pid}`),
    ]);
    if (hR.ok) setHyps((await hR.json()).items || []);
    if (eR.ok) setExps((await eR.json()).items || []);
    if (dR.ok) {
      const ds = (await dR.json()).items || [];
      setDatasets(ds);
      if (ds[0]) setAnaForm((prev) => (prev.dataset_id ? prev : { ...prev, dataset_id: ds[0].dataset_id }));
    }
    if (aR.ok) setAnalyses((await aR.json()).items || []);
    if (fR.ok) setFindings((await fR.json()).items || []);
  };

  useEffect(() => {
    if (user) loadProjects();
    else setLoading(false);
  }, [user]);

  useEffect(() => {
    if (user && activeId) loadProjectDetails(activeId);
  }, [user, activeId]);

  const activeProject = useMemo(() => projects.find((p) => p.project_id === activeId) ?? projects[0], [projects, activeId]);

  const createProject = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    const r = await authFetch("/api/v1/research/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(newProj),
    });
    if (!r.ok) {
      setError(`Create failed (HTTP ${r.status})`);
      return;
    }
    const p = await r.json();
    setNewProj({ title: "", research_question: "" });
    setActiveId(p.project_id);
    setMsg("Research project created.");
    loadProjects();
  };

  const createHypothesis = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeId) return;
    const r = await authFetch("/api/v1/research/hypotheses", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...newHyp,
        project_id: activeId,
        research_question: activeProject?.research_question || "Research question",
      }),
    });
    if (r.ok) {
      setNewHyp({ ...newHyp, title: "", null_hypothesis: "", alternative_hypothesis: "" });
      setMsg("Hypothesis added.");
      loadProjectDetails(activeId);
    } else setError(`Hypothesis create failed (HTTP ${r.status})`);
  };

  const uploadCsv = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeId || !csvFile) return;
    const fd = new FormData();
    fd.append("project_id", activeId);
    fd.append("name", csvName || csvFile.name);
    fd.append("file", csvFile);
    const r = await authFetch("/api/v1/research/datasets/import-csv", { method: "POST", body: fd });
    if (!r.ok) {
      setError(`CSV import failed (HTTP ${r.status})`);
      return;
    }
    setCsvFile(null);
    setCsvName("");
    setMsg("CSV dataset imported and validated.");
    loadProjectDetails(activeId);
  };

  const runAnalysis = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeId || !anaForm.dataset_id) return;
    setError("");
    const payload: Record<string, unknown> = {
      project_id: activeId,
      dataset_id: anaForm.dataset_id,
      method: anaForm.method,
      alpha: anaForm.alpha,
      correction: anaForm.correction,
    };
    if (anaForm.x_column.trim()) payload.x_column = anaForm.x_column.trim();
    if (anaForm.y_column.trim()) payload.y_column = anaForm.y_column.trim();
    if (anaForm.group_column.trim()) payload.group_column = anaForm.group_column.trim();

    const r = await authFetch("/api/v1/research/analyses", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (r.ok) {
      const created = await r.json();
      setSelectedAnalysisId(created.analysis_id || "");
      setMsg("Statistical analysis executed and saved with reproducible checksum.");
      loadProjectDetails(activeId);
    } else {
      const body = await r.json().catch(() => null);
      setError(typeof body?.detail === "string" ? body.detail : `Analysis failed (HTTP ${r.status})`);
    }
  };

  const createExperiment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeId || !newExp.name.trim()) return;
    setError("");
    const r = await authFetch("/api/v1/research/experiments", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...newExp, project_id: activeId }),
    });
    if (r.ok) {
      setNewExp({ name: "", study_design: "pre_post", duration_weeks: 4, sample_size_target: 10, intervention: "", control_condition: "" });
      setMsg("Experiment protocol created.");
      loadProjectDetails(activeId);
    } else {
      setError(`Experiment create failed (HTTP ${r.status})`);
    }
  };

  const freezeExperiment = async (experimentId: string) => {
    setError("");
    const r = await authFetch(`/api/v1/research/experiments/${encodeURIComponent(experimentId)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: "preregistered" }),
    });
    if (r.ok) {
      setMsg("Experiment protocol frozen (preregistered).");
      loadProjectDetails(activeId);
    } else {
      setError(`Could not freeze protocol (HTTP ${r.status})`);
    }
  };

  const createFinding = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeId || !newFinding.title.trim() || !newFinding.description.trim()) return;
    setError("");
    const r = await authFetch("/api/v1/research/findings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        project_id: activeId,
        title: newFinding.title.trim(),
        description: newFinding.description.trim(),
        analysis_id: selectedAnalysisId || analyses[0]?.analysis_id || undefined,
      }),
    });
    if (r.ok) {
      setNewFinding({ title: "", description: "" });
      setMsg("Finding logged to project record.");
      loadProjectDetails(activeId);
    } else {
      setError(`Finding log failed (HTTP ${r.status})`);
    }
  };

  const importBiomechanicsDataset = async () => {
    if (!activeId || !consentPlatformImport) return;
    setError("");
    setMsg("");
    try {
      const hR = await authFetch("/api/v1/biomechanics/history?page_size=100");
      if (!hR.ok) throw new Error(`Failed to fetch biomechanics history (HTTP ${hR.status})`);
      const items = (await hR.json()).items || [];
      if (!items.length) {
        setError("No biomechanics / video analysis assessments found to import.");
        return;
      }
      const rows = items.map((a: Record<string, unknown>, idx: number) => {
        const rep = (a.rep_analysis as Record<string, unknown>) || {};
        return {
          pseudonym_id: `ATH-SELF-${idx + 1}`,
          assessment_id: a.assessment_id,
          exercise: a.exercise,
          sport_id: a.sport_id,
          camera_view: a.camera_view,
          frames_sampled: a.frames_sampled,
          confidence: a.confidence,
          rep_count: rep.rep_count ?? null,
          rom_deg: rep.rom_deg ?? null,
          tempo_consistency_pct: rep.tempo_consistency_pct ?? null,
          created_at: a.created_at,
        };
      });
      const dsR = await authFetch("/api/v1/research/datasets", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_id: activeId,
          name: `Biomechanics Export (${rows.length} assessments)`,
          source: "biomechanics_assessments",
          rows,
          units: { rom_deg: "deg", tempo_consistency_pct: "%" },
        }),
      });
      if (!dsR.ok) throw new Error(`Dataset import failed (HTTP ${dsR.status})`);
      setMsg(`Imported ${rows.length} real biomechanics assessment(s) as a validated dataset.`);
      loadProjectDetails(activeId);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Biomechanics import failed");
    }
  };

  const runPower = async (e: React.FormEvent) => {
    e.preventDefault();
    const r = await authFetch("/api/v1/research/power-analysis", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(powerForm),
    });
    if (r.ok) setPowerRes(await r.json());
  };

  const askAssistant = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeId || prompt.trim().length < 3) {
      setError("Enter at least 3 characters for the AI Research Assistant.");
      return;
    }
    setAssistantBusy(true);
    setError("");
    try {
      const r = await authFetch("/api/v1/research/assistant", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          project_id: activeId,
          prompt: prompt.trim(),
          analysis_id: selectedAnalysisId || analyses[0]?.analysis_id || undefined,
        }),
      });
      if (!r.ok) {
        const body = await r.json().catch(() => null);
        const detail = typeof body?.detail === "string" ? body.detail : `Assistant unavailable (HTTP ${r.status})`;
        throw new Error(detail);
      }
      const d: AssistantResponse = await r.json();
      setAssistantOut(d);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Assistant request failed");
    } finally {
      setAssistantBusy(false);
    }
  };

  const exportReport = async (format: "pdf" | "json") => {
    if (!activeId) return;
    const gen = await authFetch(`/api/v1/research/reports/${encodeURIComponent(activeId)}`, { method: "POST" });
    if (!gen.ok) {
      setError(`Report generation failed (HTTP ${gen.status})`);
      return;
    }
    const rep = await gen.json();
    const dl = await authFetch(`/api/v1/research/reports/${encodeURIComponent(rep.report_id)}/download?format=${format}`);
    if (!dl.ok) {
      setError(`Download failed (HTTP ${dl.status})`);
      return;
    }
    triggerBlobDownload(await dl.blob(), `${rep.report_id}.${format}`);
  };

  if (!user) {
    return (
      <div className="space-y-6">
        <PageHeader eyebrow="Performance Research" title="Research Lab">
          Compare controlled trials, manage datasets, run statistical tests, and clearly distinguish association from causation.
        </PageHeader>
        <AuthGate
          title="Sign in to access Research Lab"
          description="Create projects, register hypotheses, validate CSV datasets, execute statistical analyses, and generate scientific reports."
        />
      </div>
    );
  }
  if (loading) return <Loading>Loading Research Lab…</Loading>;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Performance Research"
        title="Research Lab"
        actions={
          activeProject && (
            <>
              <button type="button" onClick={() => exportReport("pdf")} className="btn-secondary text-xs">
                <Download size={14} aria-hidden="true" />
                Export PDF
              </button>
              <button type="button" onClick={() => exportReport("json")} className="btn-secondary text-xs">
                <Download size={14} aria-hidden="true" />
                Export JSON
              </button>
            </>
          )
        }
      >
        Compare controlled trials and review statistical evidence. Descriptive metrics, statistical associations, and causal claims are explicitly separated.
      </PageHeader>

      {error && <ErrorNote>{error}</ErrorNote>}
      {msg && (
        <p role="status" className="rounded-card border border-lime/30 bg-lime-soft px-4 py-2.5 text-sm text-lime">
          {msg}
        </p>
      )}

      {/* Split Two-Column Showcase matching approved Figma */}
      <div className="grid gap-5 lg:grid-cols-[1fr_1.4fr]">
        {/* Left Project / Experiment Selector */}
        <section className="card min-w-0 space-y-4">
          <h2 className="font-display text-xl font-semibold text-ink">Research Projects</h2>
          {projects.length === 0 ? (
            <Empty icon={FlaskConical}>No research projects yet. Create one below to begin.</Empty>
          ) : (
            <div className="space-y-2">
              {projects.map((p) => {
                const isActive = p.project_id === activeProject?.project_id;
                return (
                  <button
                    key={p.project_id}
                    type="button"
                    onClick={() => setActiveId(p.project_id)}
                    className={`flex min-h-[3.25rem] w-full items-center justify-between gap-3 rounded-xl border px-4 py-3 text-left text-sm transition-all ${
                      isActive
                        ? "border-lime/40 bg-lime-soft/50 text-lime font-medium"
                        : "border-line bg-obsidian/50 text-muted hover:border-edge hover:text-ink"
                    }`}
                  >
                    <span className="truncate">{p.title}</span>
                    <ChevronRight size={15} className="shrink-0" aria-hidden="true" />
                  </button>
                );
              })}
            </div>
          )}

          <form onSubmit={createProject} className="space-y-2.5 border-t border-line/70 pt-4">
            <p className="font-mono text-[10.5px] uppercase tracking-[0.14em] text-muted">New Project</p>
            <input
              required
              type="text"
              placeholder="Project title"
              value={newProj.title}
              onChange={(e) => setNewProj({ ...newProj, title: e.target.value })}
              className="obs-input"
            />
            <input
              required
              type="text"
              placeholder="Primary research question"
              value={newProj.research_question}
              onChange={(e) => setNewProj({ ...newProj, research_question: e.target.value })}
              className="obs-input"
            />
            <button type="submit" className="btn-primary w-full">
              <Plus size={15} aria-hidden="true" />
              Create Project
            </button>
          </form>
        </section>

        {/* Right Comparison / Evidence Summary Panel matching approved Figma */}
        <section className="card min-w-0 space-y-5">
          {activeProject ? (
            <>
              <div className="space-y-1">
                <p className="font-mono text-[10.5px] uppercase tracking-[0.16em] text-muted">
                  {datasets.length} datasets · {analyses.length} analyses · {hyps.length} hypotheses
                </p>
                <h2 className="font-display text-2xl font-semibold text-ink">{activeProject.title}</h2>
                <p className="text-sm text-muted">{activeProject.research_question}</p>
              </div>

              {datasets.length > 0 ? (
                <div className="space-y-4">
                  {datasets.slice(0, 4).map((ds, i) => (
                    <div key={ds.dataset_id} className="space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="text-ink font-medium">{ds.name}</span>
                        <span className="font-mono text-ink tabular-nums">
                          {ds.quality.quality_score.toFixed(0)}% quality · n={ds.quality.row_count}
                        </span>
                      </div>
                      <div className="h-2.5 w-full overflow-hidden rounded-full bg-surface-2">
                        <div
                          className={`h-full rounded-full ${i % 2 === 0 ? "bg-cyan" : "bg-lime"}`}
                          style={{ width: `${Math.max(4, Math.min(100, ds.quality.quality_score))}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <Empty>Import a CSV dataset in the Datasets tab to visualize quality scores and run statistical tests.</Empty>
              )}

              {analyses.length > 0 && (
                <div className="rounded-xl border border-line bg-obsidian/60 p-4 text-xs space-y-1">
                  <p className="font-mono uppercase tracking-wider text-lime">Latest Analysis</p>
                  <p className="font-mono text-sm text-ink">
                    {analyses[0].method} · p = {analyses[0].result.p_value !== undefined ? analyses[0].result.p_value.toFixed(4) : "—"} · n = {analyses[0].result.sample_size ?? "—"}
                  </p>
                  <p className="text-muted">Statistical association only — does not establish causality without randomized control.</p>
                </div>
              )}
            </>
          ) : (
            <Empty icon={FlaskConical} title="Select or create a research project">
              Your registered experiments, dataset quality comparisons, and statistical results will appear here.
            </Empty>
          )}
        </section>
      </div>

      {/* Tabbed Scientific Lab Tools */}
      {activeProject && (
        <Tabs<TabId>
          label="Research Lab sections"
          tabs={[
            ["overview", "Experiments & Findings"],
            ["hypotheses", "Hypotheses"],
            ["datasets", "Datasets & CSV"],
            ["statistics", "Statistics & Power"],
            ["assistant", "AI Research Assistant"],
          ]}
          value={tab}
          onChange={setTab}
        >
          {tab === "overview" && (
            <div className="grid gap-4 md:grid-cols-2">
              <section className="card space-y-4">
                <h3 className="font-display text-lg font-semibold">Registered Experiments ({exps.length})</h3>
                <form onSubmit={createExperiment} className="grid gap-2.5 rounded-xl border border-line bg-obsidian/40 p-3 text-xs">
                  <input required type="text" placeholder="Experiment name" value={newExp.name} onChange={(e) => setNewExp({ ...newExp, name: e.target.value })} className="obs-input" />
                  <div className="grid gap-2 sm:grid-cols-3">
                    <select value={newExp.study_design} onChange={(e) => setNewExp({ ...newExp, study_design: e.target.value })} className="obs-input">
                      <option value="pre_post">Pre / Post</option>
                      <option value="controlled_experiment">Controlled Experiment</option>
                      <option value="repeated_measures">Repeated Measures</option>
                      <option value="longitudinal">Longitudinal</option>
                      <option value="observational">Observational</option>
                      <option value="cross_sectional">Cross-Sectional</option>
                    </select>
                    <input type="number" min={1} max={104} placeholder="Weeks" value={newExp.duration_weeks} onChange={(e) => setNewExp({ ...newExp, duration_weeks: Number(e.target.value) })} className="obs-input" />
                    <input type="number" min={1} max={10000} placeholder="Target n" value={newExp.sample_size_target} onChange={(e) => setNewExp({ ...newExp, sample_size_target: Number(e.target.value) })} className="obs-input" />
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2">
                    <input type="text" placeholder="Intervention condition" value={newExp.intervention} onChange={(e) => setNewExp({ ...newExp, intervention: e.target.value })} className="obs-input" />
                    <input type="text" placeholder="Control condition" value={newExp.control_condition} onChange={(e) => setNewExp({ ...newExp, control_condition: e.target.value })} className="obs-input" />
                  </div>
                  <button type="submit" className="btn-primary w-fit text-xs">
                    <Plus size={14} aria-hidden="true" />
                    Create Experiment
                  </button>
                </form>
                {exps.length === 0 ? (
                  <p className="text-sm text-muted">No experiments registered yet.</p>
                ) : (
                  <ul className="space-y-2 text-sm">
                    {exps.map((ex) => (
                      <li key={ex.experiment_id} className="rounded-xl border border-line bg-obsidian/60 p-3 space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-medium text-ink">{ex.name}</span>
                          <div className="flex items-center gap-2">
                            <Badge tone={ex.protocol_frozen ? "cyan" : "neutral"}>
                              v{ex.protocol_version} {ex.protocol_frozen ? "Frozen" : ex.status}
                            </Badge>
                            {!ex.protocol_frozen && (
                              <button type="button" onClick={() => freezeExperiment(ex.experiment_id)} className="btn-secondary min-h-[1.75rem] px-2.5 text-[11px]">
                                Freeze Protocol
                              </button>
                            )}
                          </div>
                        </div>
                        <p className="font-mono text-xs text-muted">{ex.study_design}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
              <section className="card space-y-4">
                <h3 className="font-display text-lg font-semibold">Documented Findings ({findings.length})</h3>
                <form onSubmit={createFinding} className="grid gap-2.5 rounded-xl border border-line bg-obsidian/40 p-3 text-xs">
                  <input required type="text" placeholder="Finding title" value={newFinding.title} onChange={(e) => setNewFinding({ ...newFinding, title: e.target.value })} className="obs-input" />
                  <textarea required rows={2} placeholder="Describe the finding, effect magnitude, and limitations…" value={newFinding.description} onChange={(e) => setNewFinding({ ...newFinding, description: e.target.value })} className="obs-input" />
                  <button type="submit" className="btn-primary w-fit text-xs">
                    <Plus size={14} aria-hidden="true" />
                    Log Finding
                  </button>
                </form>
                {findings.length === 0 ? (
                  <p className="text-sm text-muted">No findings logged yet.</p>
                ) : (
                  <ul className="space-y-2 text-sm">
                    {findings.map((f) => (
                      <li key={f.finding_id} className="rounded-xl border border-line bg-obsidian/60 p-3 space-y-1">
                        {f.title && <p className="font-medium text-ink">{f.title}</p>}
                        <p className="text-xs text-muted">{f.description || f.summary}</p>
                        {f.evidence_type && <Badge tone="cyan">{f.evidence_type}</Badge>}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            </div>
          )}

          {tab === "hypotheses" && (
            <div className="space-y-4">
              <form onSubmit={createHypothesis} className="card grid gap-3 md:grid-cols-3">
                <input required type="text" placeholder="Hypothesis title" value={newHyp.title} onChange={(e) => setNewHyp({ ...newHyp, title: e.target.value })} className="obs-input" />
                <input required type="text" placeholder="Null hypothesis (H₀)" value={newHyp.null_hypothesis} onChange={(e) => setNewHyp({ ...newHyp, null_hypothesis: e.target.value })} className="obs-input" />
                <input required type="text" placeholder="Alternative hypothesis (H₁)" value={newHyp.alternative_hypothesis} onChange={(e) => setNewHyp({ ...newHyp, alternative_hypothesis: e.target.value })} className="obs-input" />
                <button type="submit" className="btn-primary md:col-span-3 md:w-fit">
                  <Plus size={15} aria-hidden="true" />
                  Register Hypothesis
                </button>
              </form>
              <div className="grid gap-3 md:grid-cols-2">
                {hyps.map((h) => (
                  <div key={h.hypothesis_id} className="card space-y-2 text-sm">
                    <div className="flex justify-between gap-2">
                      <p className="font-semibold text-ink">{h.title}</p>
                      <Badge tone="lime">{h.status}</Badge>
                    </div>
                    <p className="text-xs text-muted"><strong className="text-ink">H₀:</strong> {h.null_hypothesis}</p>
                    <p className="text-xs text-muted"><strong className="text-cyan">H₁:</strong> {h.alternative_hypothesis}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab === "datasets" && (
            <div className="grid gap-4 lg:grid-cols-2">
              <form onSubmit={uploadCsv} className="card space-y-3">
                <h3 className="font-display text-lg font-semibold">Import CSV Dataset</h3>
                <div className="grid gap-3 md:grid-cols-2">
                  <input type="text" placeholder="Dataset name" value={csvName} onChange={(e) => setCsvName(e.target.value)} className="obs-input" />
                  <input type="file" accept=".csv,text/csv" onChange={(e) => setCsvFile(e.target.files?.[0] ?? null)} className="obs-input py-2 text-xs" />
                </div>
                <button type="submit" disabled={!csvFile} className="btn-primary">
                  <Upload size={15} aria-hidden="true" />
                  Import &amp; Validate CSV
                </button>
              </form>

              <section className="card space-y-3">
                <h3 className="font-display text-lg font-semibold">Import from ATHLETIX AI Data</h3>
                <p className="text-xs text-muted">
                  Bring your own real Video Analysis &amp; Biomechanics assessments into this research project as a pseudonymized, checksum-verified dataset.
                </p>
                <label className="flex items-start gap-2.5 text-xs text-muted cursor-pointer">
                  <input
                    type="checkbox"
                    checked={consentPlatformImport}
                    onChange={(e) => setConsentPlatformImport(e.target.checked)}
                    className="mt-0.5 accent-lime"
                  />
                  <span>I consent to importing my own assessment measurements into this research project for statistical analysis.</span>
                </label>
                <button
                  type="button"
                  disabled={!consentPlatformImport}
                  onClick={importBiomechanicsDataset}
                  className="btn-secondary"
                >
                  Import Biomechanics Assessments
                </button>
              </section>
            </div>
          )}

          {tab === "statistics" && (
            <div className="space-y-5">
              <div className="grid gap-5 lg:grid-cols-2">
                <form onSubmit={runAnalysis} className="card space-y-3">
                  <h3 className="font-display text-lg font-semibold">Run Statistical Test</h3>
                  <select value={anaForm.dataset_id} onChange={(e) => setAnaForm({ ...anaForm, dataset_id: e.target.value })} className="obs-input">
                    <option value="">Select dataset…</option>
                    {datasets.map((d) => <option key={d.dataset_id} value={d.dataset_id}>{d.name} (n={d.quality.row_count})</option>)}
                  </select>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <select value={anaForm.method} onChange={(e) => setAnaForm({ ...anaForm, method: e.target.value })} className="obs-input">
                      <option value="descriptive">Descriptive statistics</option>
                      <option value="paired_ttest">Paired t-test</option>
                      <option value="independent_ttest">Independent t-test</option>
                      <option value="mann_whitney_u">Mann-Whitney U</option>
                      <option value="wilcoxon">Wilcoxon signed-rank</option>
                      <option value="one_way_anova">One-way ANOVA</option>
                      <option value="pearson">Pearson correlation (r)</option>
                      <option value="spearman">Spearman correlation (ρ)</option>
                      <option value="linear_regression">Linear regression</option>
                      <option value="chi_square">Chi-square test</option>
                    </select>
                    <select value={anaForm.correction} onChange={(e) => setAnaForm({ ...anaForm, correction: e.target.value })} className="obs-input">
                      <option value="none">No correction</option>
                      <option value="bonferroni">Bonferroni</option>
                      <option value="holm">Holm-Bonferroni</option>
                      <option value="fdr_bh">Benjamini-Hochberg (FDR)</option>
                    </select>
                  </div>
                  <div className="grid gap-3 sm:grid-cols-4">
                    <input type="text" placeholder="X column" value={anaForm.x_column} onChange={(e) => setAnaForm({ ...anaForm, x_column: e.target.value })} className="obs-input" />
                    <input type="text" placeholder="Y column" value={anaForm.y_column} onChange={(e) => setAnaForm({ ...anaForm, y_column: e.target.value })} className="obs-input" />
                    <input type="text" placeholder="Group col" value={anaForm.group_column} onChange={(e) => setAnaForm({ ...anaForm, group_column: e.target.value })} className="obs-input" />
                    <input type="number" step="0.01" min="0.001" max="0.49" aria-label="Alpha" value={anaForm.alpha} onChange={(e) => setAnaForm({ ...anaForm, alpha: Number(e.target.value) })} className="obs-input" />
                  </div>
                  <button type="submit" disabled={!anaForm.dataset_id} className="btn-primary">Execute Analysis</button>
                </form>

                <form onSubmit={runPower} className="card space-y-3">
                  <h3 className="flex items-center gap-2 font-display text-lg font-semibold">
                    <Calculator size={16} className="text-cyan" aria-hidden="true" />
                    Power Analysis
                  </h3>
                  <div className="grid gap-3 sm:grid-cols-3 text-xs">
                    <label className="flex flex-col gap-1 text-muted">
                      Effect size (d)
                      <input type="number" step="0.1" value={powerForm.effect_size_d} onChange={(e) => setPowerForm({ ...powerForm, effect_size_d: Number(e.target.value) })} className="obs-input" />
                    </label>
                    <label className="flex flex-col gap-1 text-muted">
                      Alpha (α)
                      <input type="number" step="0.01" value={powerForm.alpha} onChange={(e) => setPowerForm({ ...powerForm, alpha: Number(e.target.value) })} className="obs-input" />
                    </label>
                    <label className="flex flex-col gap-1 text-muted">
                      Power (1-β)
                      <input type="number" step="0.05" value={powerForm.power} onChange={(e) => setPowerForm({ ...powerForm, power: Number(e.target.value) })} className="obs-input" />
                    </label>
                  </div>
                  <button type="submit" className="btn-secondary">Estimate Sample Size</button>
                  {powerRes && (
                    <pre className="overflow-auto rounded-lg border border-line bg-obsidian p-3 font-mono text-xs text-lime">
                      {JSON.stringify(powerRes, null, 2)}
                    </pre>
                  )}
                </form>
              </div>

              {analyses.length > 0 && (
                <section className="card space-y-3">
                  <h3 className="font-display text-lg font-semibold">Saved Analyses ({analyses.length})</h3>
                  <div className="overflow-x-auto">
                    <table className="text-xs">
                      <thead>
                        <tr>
                          <th>Method</th>
                          <th>n</th>
                          <th>Statistic</th>
                          <th>p-value</th>
                          <th>Adj. p</th>
                          <th>Effect Size</th>
                          <th>Status</th>
                        </tr>
                      </thead>
                      <tbody>
                        {analyses.map((a) => (
                          <tr
                            key={a.analysis_id}
                            onClick={() => setSelectedAnalysisId(a.analysis_id)}
                            className={`cursor-pointer hover:bg-elevated ${selectedAnalysisId === a.analysis_id ? "bg-lime-soft/20" : ""}`}
                          >
                            <td className="font-mono text-ink">{a.method}</td>
                            <td className="font-mono tabular-nums">{a.result.sample_size ?? "—"}</td>
                            <td className="font-mono tabular-nums">{typeof a.result.statistic === "number" ? a.result.statistic.toFixed(4) : "—"}</td>
                            <td className="font-mono tabular-nums text-lime">{typeof a.result.p_value === "number" ? a.result.p_value.toFixed(4) : "—"}</td>
                            <td className="font-mono tabular-nums text-cyan">{typeof a.result.adjusted_p_value === "number" ? a.result.adjusted_p_value.toFixed(4) : "—"}</td>
                            <td className="font-mono tabular-nums">{typeof a.result.effect_size === "number" ? a.result.effect_size.toFixed(3) : "—"}</td>
                            <td><Badge tone={a.result.status === "ok" ? "lime" : "warn"}>{a.result.status}</Badge></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}
            </div>
          )}

          {tab === "assistant" && (
            <form onSubmit={askAssistant} className="card space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="flex items-center gap-2 font-display text-lg font-semibold">
                  <Sparkles size={16} className="text-lime" aria-hidden="true" />
                  AI Research Assistant
                </h3>
                {assistantOut?.generation_mode && (
                  <Badge tone="cyan">{assistantOut.generation_mode}</Badge>
                )}
              </div>
              <textarea
                rows={3}
                placeholder="Ask about study design, confounders, effect size interpretation, or data limitations…"
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                className="obs-input"
              />
              <button type="submit" disabled={assistantBusy} className="btn-primary">
                {assistantBusy ? "Analyzing…" : "Ask Assistant"}
              </button>
              {assistantOut && (
                <div className="space-y-3 rounded-xl border border-line bg-obsidian p-4 text-sm text-slate-200">
                  <p className="leading-relaxed text-ink">{assistantOut.response}</p>
                  {assistantOut.suggestions && assistantOut.suggestions.length > 0 && (
                    <div>
                      <p className="font-mono text-[10.5px] uppercase tracking-wider text-lime">Suggestions</p>
                      <ul className="mt-1 space-y-1 text-xs text-slate-300">
                        {assistantOut.suggestions.map((s, i) => <li key={i}>• {s}</li>)}
                      </ul>
                    </div>
                  )}
                  {assistantOut.potential_confounders && assistantOut.potential_confounders.length > 0 && (
                    <div>
                      <p className="font-mono text-[10.5px] uppercase tracking-wider text-cyan">Potential Confounders</p>
                      <ul className="mt-1 space-y-1 text-xs text-slate-300">
                        {assistantOut.potential_confounders.map((c, i) => <li key={i}>• {c}</li>)}
                      </ul>
                    </div>
                  )}
                  {assistantOut.limitations && assistantOut.limitations.length > 0 && (
                    <div>
                      <p className="font-mono text-[10.5px] uppercase tracking-wider text-muted">Limitations</p>
                      <ul className="mt-1 space-y-1 text-xs text-muted">
                        {assistantOut.limitations.map((l, i) => <li key={i}>• {l}</li>)}
                      </ul>
                    </div>
                  )}
                </div>
              )}
            </form>
          )}
        </Tabs>
      )}
    </div>
  );
}
