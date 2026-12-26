"""Core data model for signal-sift."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Item:
    """One collected piece of content waiting to be scored."""

    title: str
    url: str
    source: str
    summary: str = ""
    published: str = ""
    score: float = 0.0
    score_reason: str = ""
    extra: dict = field(default_factory=dict)

    def text_for_scoring(self) -> str:
        parts = [self.title]
        if self.summary:
            parts.append(self.summary)
        return "\n".join(parts)[:4000]
