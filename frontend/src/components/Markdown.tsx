import ReactMarkdown, { type Components } from "react-markdown";

// react-markdown builds React elements. Without rehype-raw, HTML in model output is shown as text, never parsed.
// Links and images are not rendered, so a response cannot send the reader or the browser anywhere.
const sub: Components["h1"] = ({ children }) => <h3 className="text-lg font-bold">{children}</h3>;
const minor: Components["h1"] = ({ children }) => <h4 className="font-bold">{children}</h4>;
const components: Components = {
  h1: sub, h2: sub, h3: sub, h4: minor, h5: minor, h6: minor,
  ul: ({ children }) => <ul className="list-disc space-y-1 pl-5">{children}</ul>,
  ol: ({ children, start }) => <ol start={start} className="list-decimal space-y-1 pl-5">{children}</ol>,
  blockquote: ({ children }) => <blockquote className="space-y-2 border-l-2 border-edge pl-3 text-slate-300">{children}</blockquote>,
  pre: ({ children }) => <pre tabIndex={0} className="overflow-x-auto rounded-md border border-line bg-night p-3 text-sm">{children}</pre>,
  code: ({ children, className }) => <code className={`rounded bg-night px-1 ${className ?? ""}`}>{children}</code>,
};
const blocked = ["a", "img"];

export function Markdown({ text, inline = false }: { text: string; inline?: boolean }) {
  const body = <ReactMarkdown components={inline ? { ...components, p: ({ children }) => <>{children}</> } : components}
    disallowedElements={blocked} unwrapDisallowed>{text}</ReactMarkdown>;
  return inline ? body : <div className="space-y-2 break-words">{body}</div>;
}
