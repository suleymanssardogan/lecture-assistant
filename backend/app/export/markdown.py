from app.db.models import Action, Concept, Lecture, Section


def _fmt_ts(sec: float) -> str:
    total = int(sec)
    m, s = divmod(total, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def render_lecture_markdown(
    lecture: Lecture,
    sections: list[Section],
    concepts: list[Concept],
    actions: list[Action],
) -> str:
    """Render lecture notes, concepts, and actions into clean Markdown."""
    lines: list[str] = [f"# {lecture.title}", ""]
    meta_parts = []
    if getattr(lecture, "session_type", None):
        meta_parts.append(f"Tür: {lecture.session_type}")
    if lecture.recorded_at:
        meta_parts.append(f"Tarih: {lecture.recorded_at.isoformat()}")
    if lecture.language:
        meta_parts.append(f"Dil: {lecture.language}")
    if lecture.duration_sec:
        meta_parts.append(f"Süre: {_fmt_ts(lecture.duration_sec)}")
    if meta_parts:
        lines.append(" | ".join(meta_parts))
        lines.append("")

    lines.append("## Bölüm Notları")
    if not sections:
        lines.append("_Henüz bölüm özeti yok._")
    else:
        for sec in sections:
            lines.append(f"- **[{_fmt_ts(sec.start_sec)} - {_fmt_ts(sec.end_sec)}]** {sec.summary}")
    lines.append("")

    lines.append("## Kavramlar")
    if not concepts:
        lines.append("_Kavram bulunamadı._")
    else:
        for c in concepts:
            lines.append(f"- **{c.term}** ({_fmt_ts(c.source_start_sec)}): {c.definition}")
    lines.append("")

    lines.append("## Aksiyonlar & Kararlar")
    if not actions:
        lines.append("_Aksiyon bulunamadı._")
    else:
        for a in actions:
            check = "x" if a.approved else " "
            due = f" — Tarih: {a.due_date.isoformat()}" if a.due_date else (f" — ({a.due_text})" if a.due_text else "")
            lines.append(
                f"- [{check}] **[{a.kind.upper()}]** {a.text}{due} _(kayıt: {_fmt_ts(a.source_start_sec)})_"
            )
    lines.append("")
    return "\n".join(lines)
