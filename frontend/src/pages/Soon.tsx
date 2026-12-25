import { Link } from "react-router-dom";
import { PageHeader } from "../components/ui";

const about: Record<string, string> = {
  "Training Arena": "Guided drill sessions, so technique findings can be practised and not only read.",
  "Training Plan": "A schedule built around your assessment findings, to give sessions a clear priority.",
  "Athlete Evolution": "Long-term progress across assessments, to show what is changing over months.",
  "Digital Twin": "A movement model of the athlete, for exploring how technique changes might look.",
  "Research Lab": "Deeper tools for coaches and analysts to study movement data.",
  "Settings": "Account, data retention and AI provider preferences. For now these are set in the backend environment file.",
};

export function Soon({ title }: { title: string }) {
  const known = title in about;
  return (
    <div className="space-y-5">
      <PageHeader title={title}>{about[title]}</PageHeader>
      <div className="card max-w-2xl space-y-3">
        {known && <p className="inline-block rounded-full border border-edge px-3 py-1 text-sm">Coming soon</p>}
        <p className="text-slate-300">{known ? "Nothing on this page works yet." : "Check the address or choose a page from the menu."}</p>
        <div className="flex flex-wrap gap-2"><Link className="btn-primary" to="/">Go to Dashboard</Link>{known && <Link className="btn-secondary" to="/lab/new">Analyse a squat</Link>}</div>
      </div>
    </div>
  );
}
