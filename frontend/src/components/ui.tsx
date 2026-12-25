import { Component, useRef, type KeyboardEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { AlertCircle, ArrowUpRight, Lock, RefreshCw, type LucideIcon } from "lucide-react";

export function Eyebrow({
  children,
  dotColor = "lime",
}: {
  children: ReactNode;
  dotColor?: "lime" | "cyan" | "warn" | "muted";
}) {
  const dot =
    dotColor === "lime"
      ? "bg-lime"
      : dotColor === "cyan"
        ? "bg-cyan"
        : dotColor === "warn"
          ? "bg-warn"
          : "bg-muted";
  return (
    <p className="inline-flex items-center gap-2 font-mono text-[11px] font-medium uppercase tracking-[0.16em] text-muted">
      <span aria-hidden="true" className={`h-1.5 w-1.5 rounded-full ${dot}`} />
      <span>{children}</span>
    </p>
  );
}

export function PageHeader({
  title,
  eyebrow,
  children,
  actions,
}: {
  title: ReactNode;
  eyebrow?: string;
  children?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 pb-2">
      <div className="min-w-0 space-y-1.5">
        {eyebrow && <Eyebrow>{eyebrow}</Eyebrow>}
        <h1 className="font-display text-3xl font-semibold tracking-[-0.025em] text-ink md:text-[2.25rem] md:leading-[1.12]">
          {title}
        </h1>
        {children && <p className="max-w-2xl text-sm leading-relaxed text-muted md:text-[0.9375rem]">{children}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2.5">{actions}</div>}
    </div>
  );
}

export function KpiCard({
  label,
  value,
  unit,
  delta,
  deltaLabel = "vs. prior period",
  icon: Icon,
  accent = "lime",
  footer,
}: {
  label: string;
  value: string | number;
  unit?: string;
  delta?: string;
  deltaLabel?: string;
  icon?: LucideIcon;
  accent?: "lime" | "cyan";
  footer?: ReactNode;
}) {
  const iconBox =
    accent === "lime"
      ? "bg-lime-soft text-lime border border-lime/25"
      : "bg-cyan-soft text-cyan border border-cyan/25";
  const pill =
    accent === "lime"
      ? "bg-lime-soft text-lime border border-lime/20"
      : "bg-cyan-soft text-cyan border border-cyan/20";
  return (
    <div className="group relative flex min-w-0 flex-col justify-between gap-3 rounded-card border border-line/70 bg-surface p-5 shadow-[0_12px_30px_-14px_rgba(5,7,11,0.75)] transition-[border-color,transform] duration-150 ease-out hover:-translate-y-0.5 hover:border-edge">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm font-medium text-muted">{label}</p>
        {Icon && (
          <span className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${iconBox}`}>
            <Icon size={15} strokeWidth={1.9} aria-hidden="true" />
          </span>
        )}
      </div>
      <div className="flex items-baseline gap-1.5">
        <span className="font-mono text-[1.85rem] font-medium leading-none tracking-[-0.03em] text-ink tabular-nums">
          {value}
        </span>
        {unit && <span className="font-mono text-xs font-medium text-muted">{unit}</span>}
      </div>
      {delta ? (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className={`inline-flex items-center gap-0.5 whitespace-nowrap rounded-md px-1.5 py-0.5 font-mono font-medium tabular-nums ${pill}`}>
            <ArrowUpRight size={12} aria-hidden="true" />
            {delta}
          </span>
          <span className="text-muted">{deltaLabel}</span>
        </div>
      ) : footer ? (
        <div className="text-xs text-muted">{footer}</div>
      ) : null}
    </div>
  );
}

export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "lime" | "cyan" | "warn" | "danger" | "neutral" | "violet";
}) {
  const styles: Record<string, string> = {
    lime: "border-lime/25 bg-lime-soft text-lime",
    cyan: "border-cyan/25 bg-cyan-soft text-cyan",
    warn: "border-warn/30 bg-warn/10 text-warn",
    danger: "border-danger/30 bg-danger/10 text-danger",
    violet: "border-violet/30 bg-violet/10 text-violet",
    neutral: "border-line bg-elevated text-muted",
  };
  return (
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-md border px-2 py-0.5 font-mono text-[11px] font-medium tracking-wide ${styles[tone]}`}>
      {children}
    </span>
  );
}

export function ProgressBar({
  value,
  max = 100,
  tone = "lime",
  label,
}: {
  value: number;
  max?: number;
  tone?: "lime" | "cyan" | "warn";
  label?: string;
}) {
  const pct = Math.max(0, Math.min(100, max > 0 ? (value / max) * 100 : 0));
  const fill = tone === "lime" ? "bg-lime" : tone === "cyan" ? "bg-cyan" : "bg-warn";
  return (
    <div
      className="h-2 w-full overflow-hidden rounded-full bg-surface-2"
      role="progressbar"
      aria-valuenow={Math.round(pct)}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={label}
    >
      <div className={`h-full rounded-full transition-all duration-300 ${fill}`} style={{ width: `${pct}%` }} />
    </div>
  );
}

export const Loading = ({ children }: { children: ReactNode }) => (
  <div role="status" className="flex items-center gap-3 rounded-card border border-line bg-surface/60 px-4 py-3 text-sm text-muted">
    <span aria-hidden="true" className="h-2 w-2 animate-pulse rounded-full bg-lime" />
    <span>{children}</span>
  </div>
);

export const Skeleton = ({ className = "h-24 w-full" }: { className?: string }) => (
  <div aria-hidden="true" className={`animate-pulse rounded-card border border-line/60 bg-elevated/60 ${className}`} />
);

export function ErrorNote({ children, onRetry }: { children: ReactNode; onRetry?: () => void }) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-danger/40 bg-danger/10 px-4 py-3 text-sm text-red-100"
    >
      <div className="flex items-center gap-2.5">
        <AlertCircle size={16} className="shrink-0 text-danger" aria-hidden="true" />
        <p>
          <span className="font-mono text-xs font-semibold uppercase tracking-wider text-danger mr-2">
            Action required:
          </span>
          {children}
        </p>
      </div>
      {onRetry && (
        <button type="button" className="btn-secondary min-h-[2.25rem] px-3 py-1 text-xs" onClick={onRetry}>
          <RefreshCw size={13} aria-hidden="true" />
          Retry
        </button>
      )}
    </div>
  );
}

export const Empty = ({
  children,
  icon: Icon,
  title,
}: {
  children: ReactNode;
  icon?: LucideIcon;
  title?: string;
}) => (
  <div className="flex flex-col items-center justify-center gap-2 rounded-card border border-dashed border-line bg-surface/50 px-6 py-10 text-center text-sm text-muted">
    {Icon && (
      <span className="mb-1 inline-flex h-10 w-10 items-center justify-center rounded-xl border border-line bg-elevated text-muted">
        <Icon size={18} aria-hidden="true" />
      </span>
    )}
    {title && <p className="font-display text-base font-medium text-ink">{title}</p>}
    <div className="max-w-md">{children}</div>
  </div>
);

export function AuthGate({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-4 rounded-panel border border-line bg-surface px-6 py-14 text-center">
      <span className="inline-flex h-12 w-12 items-center justify-center rounded-2xl border border-lime/25 bg-lime-soft text-lime">
        <Lock size={20} aria-hidden="true" />
      </span>
      <div className="space-y-1.5">
        <h2 className="font-display text-2xl font-semibold text-ink">{title}</h2>
        <p className="max-w-md text-sm text-muted">{description}</p>
      </div>
      <div className="flex flex-wrap items-center justify-center gap-3 pt-1">
        <Link to="/login" className="btn-primary">Sign in</Link>
        <Link to="/register" className="btn-secondary">Create account</Link>
      </div>
    </div>
  );
}

/** Arrow keys, Home and End move between tabs; the panel is labelled by the active tab. */
export function Tabs<T extends string>({
  label,
  tabs,
  value,
  onChange,
  children,
}: {
  label: string;
  tabs: readonly (readonly [T, string])[];
  value: T;
  onChange: (v: T) => void;
  children: ReactNode;
}) {
  const list = useRef<HTMLDivElement>(null);
  function key(e: KeyboardEvent) {
    const i = tabs.findIndex(([id]) => id === value);
    const n = tabs.length;
    const next =
      e.key === "ArrowRight"
        ? (i + 1) % n
        : e.key === "ArrowLeft"
          ? (i + n - 1) % n
          : e.key === "Home"
            ? 0
            : e.key === "End"
              ? n - 1
              : -1;
    if (next < 0) return;
    e.preventDefault();
    onChange(tabs[next][0]);
    (list.current?.children[next] as HTMLElement).focus();
  }
  return (
    <div className="space-y-5">
      <div ref={list} role="tablist" aria-label={label} className="flex flex-wrap gap-1 border-b border-line">
        {tabs.map(([id, text]) => (
          <button
            key={id}
            type="button"
            role="tab"
            id={`tab-${id}`}
            aria-selected={id === value}
            aria-controls="tabpanel"
            tabIndex={id === value ? 0 : -1}
            onClick={() => onChange(id)}
            onKeyDown={key}
            className={`-mb-px min-h-[2.75rem] border-b-2 px-4 text-sm font-medium transition-colors ${
              id === value ? "border-lime text-lime" : "border-transparent text-muted hover:text-ink"
            }`}
          >
            {text}
          </button>
        ))}
      </div>
      <div id="tabpanel" role="tabpanel" aria-labelledby={`tab-${value}`} className="space-y-5">
        {children}
      </div>
    </div>
  );
}

/** A rendering error on one page must not blank the navigation. */
export class PageBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <ErrorNote onRetry={() => this.setState({ failed: false })}>This page could not be displayed.</ErrorNote>
    ) : (
      this.props.children
    );
  }
}
