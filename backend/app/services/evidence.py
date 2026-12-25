import re
from app.schemas.coach import CoachingFeedback, EvidenceFeedback

MARK = re.compile(r"\[(S\d+(?:\s*,\s*S\d+)*)\]")
LINK = re.compile(r"https?://[^\s\[\]()<>\"',]+|10\.\d{4,9}/[^\s\[\]()<>\"',]+")

def ids(text):
    return [i for group in MARK.findall(text) for i in re.findall(r"S\d+", group)]

def check(out, sources):
    """Reject unknown citation IDs and any DOI or URL that no retrieved source contains."""
    text = " ".join(str(v) for k, v in out.model_dump().items() if k != "citations")
    used = set(ids(text))
    if used - {x["id"] for x in sources}: raise ValueError("Unknown citation")
    known = " ".join(str(x.get(k, "")) for x in sources for k in ("url", "doi", "text", "reference"))
    if any(link.rstrip(".;:") not in known for link in LINK.findall(text)):
        raise ValueError("Unsupported DOI or URL")
    out.citations = [x["reference"][:500] for x in sources if x["id"] in used]

def build(out: CoachingFeedback, sources):
    units = [s for s in re.split(r"(?<=[.!?])\s+(?!\[S)", out.summary) if s]
    units += out.positives + out.improvements + out.exercises + out.coaching_cues
    claims = [dict(claim=u, citation_ids=ids(u)) for u in units if ids(u)]
    general = [u for u in units if not ids(u)]
    status = ("insufficient_evidence" if not sources else "general_guidance_only" if not claims
              else "partially_supported" if general else "supported")
    limits = ["The knowledge base did not provide sufficient supporting evidence."] if not sources else []
    if claims: limits.append("A citation shows which retrieved excerpt the coach pointed to. It is not an automatic check that the excerpt proves the claim.")
    elif sources: limits.append("Sources were retrieved, but none was cited. Treat this reply as general AI guidance.")
    used = {i for c in claims for i in c["citation_ids"]}
    used |= {i for t in out.safety_notes for i in ids(t)}
    cards = [dict({k: x.get(k) or "" for k in ("id", "title", "author", "published", "doi", "url")},
                  page=x.get("page") or 0, excerpt=x.get("text", "")[:400]) for x in sources if x["id"] in used]
    return EvidenceFeedback(**out.model_dump(), answer=out.summary, evidence_status=status,
                            scientific_evidence=claims, general_guidance=general, limitations=limits, sources=cards)
