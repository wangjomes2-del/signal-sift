"""Markdown briefing rendering."""

from __future__ import annotations

from datetime import datetime, timezone

from .models import Item


def render_briefing(items: list[Item], title: str = "Signal Sift Briefing") -> str:
    date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [f"# {title} — {date}", ""]
    if not items:
        lines.append("No items passed the filter today.")
        lines.append("")
        return "\n".join(lines)
    for rank, item in enumerate(items, start=1):
        lines.append(f"## {rank}. [{item.title}]({item.url})")
        meta = [f"score {item.score:.1f}/10", item.source]
        if item.score_reason:
            meta.append(item.score_reason)
        if item.published:
            meta.append(item.published)
        lines.append("")
        lines.append(" · ".join(meta))
        if item.summary:
            lines.append("")
            lines.append(item.summary.strip())
        lines.append("")
    return "\n".join(lines)
