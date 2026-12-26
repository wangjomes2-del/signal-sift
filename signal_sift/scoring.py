"""Pluggable scoring backends. Every scorer returns a 0-10 float.

- KeywordScorer: offline, deterministic, no key needed. Always available
  and used as the fallback when a remote scorer is unconfigured or fails.
- CloudflareScorer: Cloudflare Workers AI chat model. Needs
  CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN in the environment.
  The free Workers AI allowance covers thousands of short scores a day.
- JevScorer: TypeSafe Jev decision model. Needs TYPESAFE_API_KEY.
  Jev does not generate prose; it answers typed questions with a score
  and a probability distribution, which suits filtering well.

Remote scorers fail soft to the keyword score. They never raise.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request

from .models import Item

USER_AGENT = "signal-sift/0.1"
TIMEOUT = 60

DEFAULT_KEYWORDS: dict[str, float] = {
    "ai": 1.0,
    "agent": 1.0,
    "open source": 1.0,
    "release": 0.5,
    "free": 0.5,
}


def _clamp(value: float) -> float:
    return max(0.0, min(10.0, float(value)))


class KeywordScorer:
    """Weighted keyword matching over title and summary."""

    name = "keyword"

    def __init__(self, keywords: dict[str, float] | None = None, base: float = 2.0):
        self.keywords = {k.lower(): float(v) for k, v in (keywords or DEFAULT_KEYWORDS).items()}
        self.base = base

    def score(self, item: Item) -> tuple[float, str]:
        text = item.text_for_scoring().lower()
        hits: list[str] = []
        total = self.base
        for word, weight in self.keywords.items():
            if re.search(r"(?<![\w])" + re.escape(word) + r"(?![\w])", text):
                total += weight
                hits.append(word)
        # Popularity nudge for sources that report points (Hacker News).
        points = item.extra.get("points", 0)
        if points:
            total += min(2.0, points / 200.0)
        reason = "keywords: " + ", ".join(hits) if hits else "no keyword hits"
        return _clamp(total), reason


def _post_json(url: str, payload: dict, headers: dict) -> dict:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return json.loads(response.read().decode("utf-8"))


class CloudflareScorer:
    """Score with a small chat model on Cloudflare Workers AI."""

    name = "cloudflare"
    MODEL = "@cf/meta/llama-3.1-8b-instruct-fp8-fast"

    def __init__(self, fallback: KeywordScorer, account_id: str = "", api_token: str = ""):
        self.fallback = fallback
        self.account_id = account_id or os.environ.get("CLOUDFLARE_ACCOUNT_ID", "")
        self.api_token = api_token or os.environ.get("CLOUDFLARE_API_TOKEN", "")

    def score(self, item: Item) -> tuple[float, str]:
        if not self.account_id or not self.api_token:
            return self.fallback.score(item)
        prompt = (
            "Score how valuable this item is to someone tracking AI tools, "
            "open source and developer tooling. Reply with only a number "
            "from 0 to 10.\n\n" + item.text_for_scoring()
        )
        url = (
            f"https://api.cloudflare.com/client/v4/accounts/{self.account_id}"
            f"/ai/run/{self.MODEL}"
        )
        try:
            data = _post_json(
                url,
                {"messages": [{"role": "user", "content": prompt}]},
                {"Authorization": f"Bearer {self.api_token}"},
            )
            text = str(data["result"]["response"])
            match = re.search(r"\d+(?:\.\d+)?", text)
            if not match:
                raise ValueError("no number in model reply")
            return _clamp(float(match.group())), "cloudflare workers ai"
        except Exception:
            return self.fallback.score(item)


class JevScorer:
    """Score with TypeSafe Jev, a decision model with typed answers."""

    name = "jev"
    ENDPOINT = "https://api.typesafe.ai/v1/systemone"

    def __init__(self, fallback: KeywordScorer, api_key: str = ""):
        self.fallback = fallback
        self.api_key = api_key or os.environ.get("TYPESAFE_API_KEY", "")

    def score(self, item: Item) -> tuple[float, str]:
        if not self.api_key:
            return self.fallback.score(item)
        payload = {
            "state": item.text_for_scoring(),
            "model": "jev-latest",
            "questions": {
                "value": {
                    "type": "score",
                    "instructions": (
                        "How valuable is this item to someone tracking AI tools, "
                        "open source and developer tooling? 1 is worthless, "
                        "10 is must-read."
                    ),
                    "criteria": [str(i) for i in range(1, 11)],
                }
            },
        }
        try:
            data = _post_json(
                self.ENDPOINT, payload, {"Authorization": f"Bearer {self.api_key}"}
            )
            answer = data["answers"]["value"]
            # Jev returns a 0-based position on the 1-10 legend.
            value = float(answer["score"]) + 1.0
            confidence = answer.get("confidence")
            reason = "jev"
            if confidence is not None:
                reason += f" (confidence {float(confidence):.2f})"
            return _clamp(value), reason
        except Exception:
            return self.fallback.score(item)


def build_scorer(name: str, keywords: dict[str, float] | None = None):
    keyword = KeywordScorer(keywords)
    if name == "cloudflare":
        return CloudflareScorer(keyword)
    if name == "jev":
        return JevScorer(keyword)
    return keyword


def score_items(items: list[Item], scorer) -> list[Item]:
    for item in items:
        item.score, item.score_reason = scorer.score(item)
    return sorted(items, key=lambda i: i.score, reverse=True)
