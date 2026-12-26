import json
import tempfile
import unittest
from pathlib import Path

from signal_sift.briefing import render_briefing
from signal_sift.cli import load_config
from signal_sift.dedupe import dedupe, normalize_title, normalize_url
from signal_sift.models import Item
from signal_sift.scoring import KeywordScorer, build_scorer
from signal_sift.sources import parse_feed

RSS_FIXTURE = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
<title>Example Feed</title>
<item><title>New AI agent framework released</title>
<link>https://example.com/agent</link>
<description>An open source agent toolkit.</description>
<pubDate>Sat, 26 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>Weekly roundup</title>
<link>https://example.com/roundup</link>
<description>Links and notes.</description></item>
</channel></rss>
"""

ATOM_FIXTURE = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<title>Example Atom</title>
<entry><title>Atom post about benchmarks</title>
<link rel="alternate" href="https://example.com/atom-post"/>
<summary>Benchmark results inside.</summary>
<updated>2026-12-26T10:00:00Z</updated></entry>
</feed>
"""


class DedupeTests(unittest.TestCase):
    def test_normalize_title(self):
        self.assertEqual(normalize_title("  Hello,   World! "), "hello world")

    def test_normalize_url_strips_tracking(self):
        self.assertEqual(
            normalize_url("https://Example.com/post/?utm_source=x&id=3#frag"),
            "https://example.com/post?id=3",
        )

    def test_dedupe_by_title_and_url(self):
        items = [
            Item("Same Title", "https://a.example/1", "rss"),
            Item("same title!", "https://b.example/2", "rss"),
            Item("Different", "https://a.example/1?utm_medium=x", "rss"),
            Item("Unique", "https://c.example/3", "rss"),
        ]
        kept = dedupe(items)
        self.assertEqual([i.title for i in kept], ["Same Title", "Unique"])


class ScoringTests(unittest.TestCase):
    def test_keyword_score_rewards_hits(self):
        scorer = KeywordScorer({"ai": 1.0, "agent": 1.5})
        hot, reason = scorer.score(Item("AI agent ships", "", "rss"))
        cold, _ = scorer.score(Item("Cooking notes", "", "rss"))
        self.assertGreater(hot, cold)
        self.assertIn("agent", reason)

    def test_keyword_score_clamped(self):
        scorer = KeywordScorer({"ai": 100.0})
        score, _ = scorer.score(Item("ai", "", "rss"))
        self.assertEqual(score, 10.0)

    def test_remote_scorers_fail_soft_without_keys(self):
        item = Item("AI agent ships", "", "rss")
        for name in ("cloudflare", "jev"):
            scorer = build_scorer(name, {"ai": 1.0})
            scorer.account_id = getattr(scorer, "account_id", "")
            if hasattr(scorer, "api_token"):
                scorer.api_token = ""
            if hasattr(scorer, "api_key"):
                scorer.api_key = ""
            score, _ = scorer.score(item)
            self.assertGreater(score, 0.0)


class SourceParseTests(unittest.TestCase):
    def test_parse_rss_fixture(self):
        items = parse_feed(RSS_FIXTURE, "example")
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0].title, "New AI agent framework released")
        self.assertEqual(items[0].url, "https://example.com/agent")
        self.assertEqual(items[0].source, "example")

    def test_parse_atom_fixture(self):
        items = parse_feed(ATOM_FIXTURE, "example")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].url, "https://example.com/atom-post")


class BriefingTests(unittest.TestCase):
    def test_render_briefing(self):
        item = Item("Big release", "https://example.com/x", "rss", summary="Details here.")
        item.score = 8.5
        item.score_reason = "keywords: release"
        text = render_briefing([item])
        self.assertIn("[Big release](https://example.com/x)", text)
        self.assertIn("score 8.5/10", text)
        self.assertIn("Details here.", text)

    def test_render_empty(self):
        self.assertIn("No items", render_briefing([]))


class ConfigTests(unittest.TestCase):
    def test_load_config_defaults_and_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(json.dumps({"scorer": "jev", "hackernews_limit": 5}), encoding="utf-8")
            config = load_config(str(path))
        self.assertEqual(config["scorer"], "jev")
        self.assertEqual(config["hackernews_limit"], 5)
        self.assertEqual(config["feeds"], [])


if __name__ == "__main__":
    unittest.main()
