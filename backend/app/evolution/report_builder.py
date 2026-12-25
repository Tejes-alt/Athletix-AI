"""Self-contained report renderer producing structured JSON and clean downloadable PDF bytes (no external binary deps)."""


def _pdf_escape(text: str) -> str:
    safe = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in str(text))
    return safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def render_report_pdf(report: dict) -> bytes:
    """Render an athlete development report into valid PDF bytes."""
    lines: list[str] = [
        f"ATHLETIX AI - {report.get('title', 'Athlete Development Report')}",
        f"Report Type: {report.get('report_type', '')} | Generated: {str(report.get('created_at', ''))[:19]} UTC",
        f"Period: {report.get('period_days', 30)} days | Medical Diagnosis: No (athletic analytics only)",
        "-" * 78,
        "OVERVIEW:",
        f"  Overall Performance Score: {report.get('overview', {}).get('overall_performance_score', 'Insufficient data')}",
        f"  Completed Sessions: {report.get('overview', {}).get('completed_sessions', 0)}",
        f"  Total Volume (kg): {report.get('overview', {}).get('total_volume_kg', 0)}",
        f"  Consistency Score: {report.get('overview', {}).get('consistency_score', 'Insufficient data')}",
        f"  Confidence: {report.get('overview', {}).get('confidence', 'low')}",
        "",
        "IMPROVEMENTS / POSITIVE DEVELOPMENTS:",
    ]
    for item in (report.get("improvements") or ["No statistically notable improvements recorded yet."])[:8]:
        lines.append(f"  - {item}")
    lines.append("")
    lines.append("AREAS REQUIRING ATTENTION:")
    for item in (report.get("areas_requiring_attention") or ["None flagged for this period."])[:8]:
        lines.append(f"  - {item}")
    lines.append("")
    lines.append("RECOMMENDED NEXT STEPS:")
    for item in (report.get("recommendations") or ["Continue consistent training and record sessions."])[:8]:
        lines.append(f"  - {item}")
    lines.append("")
    lines.append("LIMITATIONS:")
    for item in (report.get("limitations") or ["Based solely on recorded athlete data; not medical advice."])[:6]:
        lines.append(f"  - {item}")

    # Build simple single-page Helvetica PDF stream
    content_ops = ["BT", "/F1 11 Tf", "40 760 Td", "15 TL"]
    for line in lines[:46]:
        wrapped = [line[i : i + 92] for i in range(0, max(1, len(line)), 92)]
        for seg in wrapped:
            content_ops.append(f"({_pdf_escape(seg)}) Tj T*")
    content_ops.append("ET")
    stream = "\n".join(content_ops).encode("latin-1", errors="replace")

    objs: list[bytes] = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        f"5 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1") + stream + b"\nendstream endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(f"trailer << /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1"))
    return bytes(out)
