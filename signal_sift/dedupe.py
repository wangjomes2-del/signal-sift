"""Deduplication by normalized title and URL."""

from __future__ import annotations

import re
from urllib.parse import urlparse, urlunparse

from .models import Item

_WS = re.compile(r"\s+")
_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


def normalize_title(title: str) -> str:
    lowered = title.strip().lower()
    lowered = _PUNCT.sub(" ", lowered)
    return _WS.sub(" ", lowered).strip()


def normalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if not parsed.netloc:
        return url.strip().lower()
    path = parsed.path.rstrip("/") or "/"
    # Drop tracking query parameters; keep the rest sorted for stability.
    keep = []
    for pair in parsed.query.split("&"):
        if not pair:
            continue
        key = pair.split("=", 1)[0].lower()
        if key.startswith("utm_") or key in {"ref", "source", "fbclid", "gclid"}:
            continue
        keep.append(pair)
    query = "&".join(sorted(keep))
    return urlunparse((parsed.scheme.lower(), parsed.netloc.lower(), path, "", query, ""))


def dedupe(items: list[Item]) -> list[Item]:
    """Keep the first occurrence of each normalized title or URL."""
    seen_titles: set[str] = set()
    seen_urls: set[str] = set()
    kept: list[Item] = []
    for item in items:
        title_key = normalize_title(item.title)
        url_key = normalize_url(item.url) if item.url else ""
        if title_key and title_key in seen_titles:
            continue
        if url_key and url_key in seen_urls:
            continue
        if title_key:
            seen_titles.add(title_key)
        if url_key:
            seen_urls.add(url_key)
        kept.append(item)
    return kept
