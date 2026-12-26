"""Command line interface: collect, dedupe, score, brief."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .briefing import render_briefing
from .dedupe import dedupe
from .models import Item
from .scoring import build_scorer, score_items
from .sources import fetch_github_releases, fetch_hackernews, fetch_rss

DEFAULT_CONFIG: dict = {
    "feeds": [],
    "hackernews_limit": 30,
    "github_repos": [],
    "scorer": "keyword",
    "keywords": {},
}


def load_config(path: str | None) -> dict:
    config = dict(DEFAULT_CONFIG)
    if path:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("config must be a JSON object")
        config.update(data)
    return config


def collect(config: dict) -> list[Item]:
    items: list[Item] = []
    for feed in config.get("feeds", []):
        if isinstance(feed, dict):
            items.extend(fetch_rss(feed.get("url", ""), feed.get("name", "")))
        elif isinstance(feed, str):
            items.extend(fetch_rss(feed))
    hn_limit = int(config.get("hackernews_limit", 0) or 0)
    if hn_limit > 0:
        items.extend(fetch_hackernews(hn_limit))
    for repo in config.get("github_repos", []):
        items.extend(fetch_github_releases(str(repo)))
    return items


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="signal-sift",
        description="Collect items from RSS, Hacker News and GitHub releases, "
        "score them, and emit a Markdown briefing of the best ones.",
    )
    parser.add_argument("--config", help="Path to a JSON config file")
    parser.add_argument("--top", type=int, default=20, help="Keep at most N items (default 20)")
    parser.add_argument("--min-score", type=float, default=0.0, help="Drop items below this score")
    parser.add_argument("--out", help="Write the briefing to this file instead of stdout")
    args = parser.parse_args(argv)

    config = load_config(args.config)
    items = dedupe(collect(config))
    scorer = build_scorer(str(config.get("scorer", "keyword")), config.get("keywords") or None)
    ranked = [i for i in score_items(items, scorer) if i.score >= args.min_score]
    briefing = render_briefing(ranked[: max(args.top, 0)])

    if args.out:
        Path(args.out).write_text(briefing, encoding="utf-8")
        print(f"Wrote {min(len(ranked), args.top)} items to {args.out}", file=sys.stderr)
    else:
        print(briefing)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
