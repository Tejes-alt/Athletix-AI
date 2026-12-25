"""Pure-Python downloadable PDF and JSON research report generator."""


def _pdf_escape(text: str) -> str:
    safe = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in str(text))
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def render_research_pdf(report: dict) -> bytes:
    lines = [
        f"ATHLETIX AI RESEARCH REPORT - {report.get('title', 'Untitled')}",
        f"Generated: {str(report.get('created_at', ''))[:19]} UTC | Version: {report.get('version', 1)}",
        f"Status: {report.get('project_status', '')} | Non-medical research output",
        "-" * 78,
        f"RESEARCH QUESTION: {report.get('research_question', 'Not specified')}",
        "",
        f"HYPOTHESES RECORDED: {len(report.get('hypotheses') or [])}",
    ]
    for h in (report.get("hypotheses") or [])[:4]:
        lines.append(f"  - {h.get('title', '')} [{h.get('status', '')}]")
    lines.append("")
    lines.append(f"EXPERIMENTS: {len(report.get('experiments') or [])} | DATASETS: {len(report.get('datasets') or [])} | ANALYSES: {len(report.get('analyses') or [])}")
    for a in (report.get("analyses") or [])[:5]:
        res = a.get("result") or {}
        lines.append(f"  - {a.get('method', '')}: n={res.get('sample_size', '?')}, stat={res.get('statistic', '?')}, p={res.get('p_value', '?')}")
    lines.append("")
    lines.append(f"FINDINGS: {len(report.get('findings') or [])}")
    for f in (report.get("findings") or [])[:5]:
        lines.append(f"  - {f.get('title', '')} ({f.get('status', '')})")
    lines.append("")
    lines.append("LIMITATIONS:")
    lines.append("  - Statistical results are computed deterministically via NumPy/SciPy/pandas.")
    lines.append("  - Correlation or observational designs do not establish causation.")

    ops = ["BT", "/F1 10 Tf", "40 760 Td", "14 TL"]
    for line in lines[:48]:
        for i in range(0, max(1, len(line)), 96):
            ops.append(f"({_pdf_escape(line[i:i+96])}) Tj T*")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1", errors="replace")

    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1") + stream + b"\nendstream endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for o in objs:
        offsets.append(len(out))
        out.extend(o)
    xref = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("latin-1"))
    return bytes(out)
