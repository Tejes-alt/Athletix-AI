import { Component, useRef, type KeyboardEvent, type ReactNode } from "react";

export function PageHeader({ title, children, actions }: { title: ReactNode; children?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 border-b border-line pb-4">
      <div className="min-w-0"><h1>{title}</h1>{children && <p className="mt-1 max-w-2xl text-slate-300">{children}</p>}</div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}
export const Loading = ({ children }: { children: ReactNode }) => <p role="status" className="flex items-center gap-2 text-muted"><span aria-hidden="true" className="h-2 w-2 animate-pulse rounded-full bg-cyan" />{children}</p>;
export function ErrorNote({ children, onRetry }: { children: ReactNode; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-3 rounded-md border border-red-400/50 bg-red-500/10 px-4 py-2 text-red-200">
      <p>{children}</p>{onRetry && <button type="button" className="btn-secondary" onClick={onRetry}>Retry</button>}
    </div>
  );
}
export const Empty = ({ children }: { children: ReactNode }) => <div className="rounded-xl border border-dashed border-edge p-6 text-center text-muted">{children}</div>;

/** Arrow keys, Home and End move between tabs; the panel is labelled by the active tab. */
export function Tabs<T extends string>({ label, tabs, value, onChange, children }: { label: string; tabs: readonly (readonly [T, string])[]; value: T; onChange: (v: T) => void; children: ReactNode }) {
  const list = useRef<HTMLDivElement>(null);
  function key(e: KeyboardEvent) {
    const i = tabs.findIndex(([id]) => id === value), n = tabs.length;
    const next = e.key === "ArrowRight" ? (i + 1) % n : e.key === "ArrowLeft" ? (i + n - 1) % n : e.key === "Home" ? 0 : e.key === "End" ? n - 1 : -1;
    if (next < 0) return;
    e.preventDefault(); onChange(tabs[next][0]);
    (list.current?.children[next] as HTMLElement).focus();
  }
  return (
    <div className="space-y-5">
      <div ref={list} role="tablist" aria-label={label} className="flex gap-1 border-b border-line">
        {tabs.map(([id, text]) => <button key={id} type="button" role="tab" id={`tab-${id}`} aria-selected={id === value} aria-controls="tabpanel" tabIndex={id === value ? 0 : -1}
          onClick={() => onChange(id)} onKeyDown={key} className={`-mb-px border-b-2 px-4 font-bold ${id === value ? "border-cyan text-cyan" : "border-transparent text-muted hover:text-slate-100"}`}>{text}</button>)}
      </div>
      <div id="tabpanel" role="tabpanel" aria-labelledby={`tab-${value}`} className="space-y-5">{children}</div>
    </div>
  );
}

/** A rendering error on one page must not blank the navigation. */
export class PageBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed ? <ErrorNote onRetry={() => this.setState({ failed: false })}>This page could not be displayed.</ErrorNote> : this.props.children;
  }
}
