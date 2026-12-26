"""Fetchers for RSS/Atom feeds, Hacker News, and GitHub releases.

Standard library only. Every fetcher fails soft: on a network or parse
error it returns an empty list instead of raising, so one broken source
never sinks the whole run.
"""

from __future__ import annotations

import html
import json
import re
import urllib.request
import xml.etree.ElementTree as ET

from .models import Item

USER_AGENT = "signal-sift/0.1 (+https://github.com/wangjomes2-del/signal-sift)"
TIMEOUT = 20


def _get(url: str, accept: str = "*/*") -> bytes:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": accept}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read()


def _text(element: ET.Element | None) -> str:
    if element is None or element.text is None:
        return ""
    return element.text.strip()


def _clean(text: str) -> str:
    """Strip HTML tags/entities from feed summaries."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


def parse_feed(xml_bytes: bytes, source_name: str = "") -> list[Item]:
    """Parse RSS 2.0 or Atom bytes into Items. Pure function, testable."""
    root = ET.fromstring(xml_bytes)
    items: list[Item] = []

    # RSS 2.0: channel/item
    for node in root.iter("item"):
        title = _text(node.find("title"))
        link = _text(node.find("link"))
        if not title:
            continue
        items.append(
            Item(
                title=title,
                url=link,
                source=source_name or "rss",
                summary=_clean(_text(node.find("description")))[:500],
                published=_text(node.find("pubDate")),
            )
        )
    if items:
        return items

    # Atom: feed/entry with namespaced tags
    ns = {"a": "http://www.w3.org/2005/Atom"}
    for node in root.findall("a:entry", ns):
        title = _text(node.find("a:title", ns))
        if not title:
            continue
        link = ""
        for link_node in node.findall("a:link", ns):
            if link_node.get("rel") in (None, "alternate"):
                link = link_node.get("href", "")
                break
        summary = _text(node.find("a:summary", ns)) or _text(node.find("a:content", ns))
        items.append(
            Item(
                title=title,
                url=link,
                source=source_name or "atom",
                summary=_clean(summary)[:500],
                published=_text(node.find("a:updated", ns)),
            )
        )
    return items


def fetch_rss(url: str, source_name: str = "") -> list[Item]:
    try:
        return parse_feed(_get(url, accept="application/rss+xml, application/atom+xml, text/xml"), source_name or url)
    except Exception:
        return []


def fetch_hackernews(limit: int = 30) -> list[Item]:
    """Top stories from the public Hacker News Firebase API."""
    try:
        ids = json.loads(_get("https://hacker-news.firebaseio.com/v0/topstories.json"))
    except Exception:
        return []
    items: list[Item] = []
    for story_id in ids[: max(limit, 0)]:
        try:
            story = json.loads(
                _get(f"https://hacker-news.firebaseio.com/v0/item/{story_id}.json")
            )
        except Exception:
            continue
        if not story or not story.get("title"):
            continue
        items.append(
            Item(
                title=story["title"],
                url=story.get("url") or f"https://news.ycombinator.com/item?id={story_id}",
                source="hackernews",
                summary="",
                extra={"points": story.get("score", 0), "comments": story.get("descendants", 0)},
            )
        )
    return items


def fetch_github_releases(repo: str, limit: int = 5) -> list[Item]:
    """Latest releases of one public repo, given as ``owner/name``."""
    url = f"https://api.github.com/repos/{repo}/releases?per_page={max(limit, 1)}"
    try:
        releases = json.loads(_get(url, accept="application/vnd.github+json"))
    except Exception:
        return []
    items: list[Item] = []
    for release in releases if isinstance(releases, list) else []:
        name = release.get("name") or release.get("tag_name") or ""
        if not name:
            continue
        items.append(
            Item(
                title=f"{repo} {name}",
                url=release.get("html_url", ""),
                source=f"github:{repo}",
                summary=(release.get("body") or "")[:500],
                published=release.get("published_at", ""),
            )
        )
    return items
