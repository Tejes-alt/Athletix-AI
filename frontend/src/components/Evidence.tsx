type Source = { id: string; title: string; author: string; published: string; doi: string; url: string; page: number; excerpt: string };
type Claim = { claim: string; citation_ids: string[] };
export type Feedback = Record<string, any> & {
  evidence_status?: keyof typeof STATUS;
  scientific_evidence?: Claim[];
  general_guidance?: string[];
  limitations?: string[];
  sources?: Source[];
};

const STATUS = {
  supported: ["Cites approved sources", "border-cyan"],
  partially_supported: ["Partly cited: uncited advice is general AI guidance", "border-cyan"],
  general_guidance_only: ["General AI guidance, no source cited", "border-line"],
  insufficient_evidence: ["Insufficient evidence in the knowledge base: general AI guidance", "border-amber-400"],
} as const;

export function Origin({ feedback, text }: { feedback: Feedback; text: string }) {
  if (!feedback.evidence_status) return null;
  return <span className="ml-2 text-xs text-muted">{/\[S\d+/.test(text) ? "Cited" : "General AI guidance"}</span>;
}

export function Evidence({ feedback }: { feedback?: Feedback }) {
  if (!feedback?.evidence_status) return null; // replies saved before evidence tracking
  const [label, border] = STATUS[feedback.evidence_status];
  return (
    <section aria-label="Evidence" className={`space-y-2 border-l-2 pl-3 text-sm ${border}`}>
      <p className="font-bold">{label}</p>
      {feedback.limitations?.map((t) => <p key={t} className="text-muted">{t}</p>)}
      {!!feedback.scientific_evidence?.length && (
        <details>
          <summary className="cursor-pointer py-1 font-medium">Cited claims ({feedback.scientific_evidence.length})</summary>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-muted">
            {feedback.scientific_evidence.map((c, i) => (
              <li key={i}>{c.claim} <span className="text-xs text-cyan">[{c.citation_ids.join(", ")}]</span></li>
            ))}
          </ul>
        </details>
      )}
      {!!feedback.general_guidance?.length && (
        <details>
          <summary className="cursor-pointer py-1 font-medium">General coaching guidance ({feedback.general_guidance.length})</summary>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-muted">
            {feedback.general_guidance.map((g, i) => <li key={i}>{g}</li>)}
          </ul>
        </details>
      )}
      {!!feedback.sources?.length && (
        <details>
          <summary className="cursor-pointer py-1 font-medium">Sources ({feedback.sources.length})</summary>
          <ul className="mt-1 space-y-2">
            {feedback.sources.map((s) => (
              <li key={s.id} className="break-words rounded-md border border-line p-2">
                <p className="font-bold">[{s.id}] {s.title}</p>
                <p className="text-muted">{[s.author, s.published || "Date not provided", s.page ? `p. ${s.page}` : ""].filter(Boolean).join(" · ")}</p>
                {s.doi && <p>DOI: {s.doi}</p>}
                {/^https?:\/\//i.test(s.url) ? (
                  <a className="link" href={s.url} target="_blank" rel="noreferrer">{s.url}</a>
                ) : (
                  <p>{s.url}</p>
                )}
                <p className="mt-1 text-muted">{s.excerpt}</p>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
