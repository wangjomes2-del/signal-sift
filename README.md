# signal-sift

Collect items from RSS/Atom feeds, Hacker News top stories, and GitHub
releases. Deduplicate them, score each one, and emit a Markdown briefing
of only the items worth your time.

The idea is simple: collection is cheap, attention is not. Most feed
readers show you everything in chronological order. signal-sift instead
puts a scoring step between collection and reading, so a few hundred
raw items become a short ranked list.

- Python 3.10+, standard library only. Nothing to install beyond Python.
- Three sources built in: RSS/Atom, Hacker News (Firebase API),
  GitHub releases (public API).
- Pluggable scoring: offline keyword weights, Cloudflare Workers AI
  (free daily allowance), or TypeSafe Jev (decision model with typed
  scores and confidence).
- Every remote scorer fails soft to the keyword score, so a missing key
  or a network hiccup never sinks a run.
- Output is plain Markdown you can read, diff, commit, or pipe anywhere.

## Quickstart

```bash
git clone https://github.com/wangjomes2-del/signal-sift
cd signal-sift
python3 -m signal_sift --config examples/config.example.json --top 10
```

That prints a briefing to stdout. Write it to a file instead:

```bash
python3 -m signal_sift --config config.json --top 20 --min-score 4 --out briefing.md
```

Or install the console script:

```bash
pip install .
signal-sift --config config.json
```

## Configuration

One JSON file. Every field is optional.

```json
{
  "feeds": [
    {"name": "simonwillison", "url": "https://simonwillison.net/atom/everything/"},
    "https://huggingface.co/blog/feed.xml"
  ],
  "hackernews_limit": 30,
  "github_repos": ["python/cpython"],
  "scorer": "keyword",
  "keywords": {"ai": 1.0, "agent": 1.5, "open source": 1.0}
}
```

- `feeds` — RSS or Atom URLs, either plain strings or `{name, url}` objects.
- `hackernews_limit` — how many top stories to pull. `0` disables it.
- `github_repos` — `owner/name` list; the latest releases of each are collected.
- `scorer` — `keyword`, `cloudflare`, or `jev`.
- `keywords` — word or phrase to weight, used by the keyword scorer and
  as the fallback for the remote scorers.

## Scoring backends

All scorers return a 0–10 score plus a short reason.

**Keyword** (default). Weighted keyword matching over title and summary,
plus a small popularity nudge for Hacker News points. Offline,
deterministic, free. Good enough to cut obvious noise.

**Cloudflare Workers AI.** Set `CLOUDFLARE_ACCOUNT_ID` and
`CLOUDFLARE_API_TOKEN`, then `"scorer": "cloudflare"`. A small chat
model rates each item. Workers AI includes a free daily allowance
(10,000 Neurons/day at the time of writing), and one short score costs
roughly one Neuron, so bulk first-pass filtering is effectively free.

**TypeSafe Jev.** Set `TYPESAFE_API_KEY`, then `"scorer": "jev"`. Jev
is a decision model: it does not generate prose, it answers typed
questions. signal-sift asks one score question on a 1–10 rubric and
records the returned confidence next to the score. That makes it a good
second pass over items that already survived a cheap filter.

A practical setup is two-stage: Cloudflare for volume, Jev for judgment
on the shortlist. The keyword scorer stays as the safety net under both.

## Architecture

```
signal_sift/
  models.py    Item dataclass
  sources.py   RSS/Atom, Hacker News, GitHub release fetchers (fail soft)
  dedupe.py    normalized title + URL deduplication
  scoring.py   keyword / Cloudflare / Jev scorers behind one interface
  briefing.py  Markdown rendering
  cli.py       argparse front end: collect -> dedupe -> score -> brief
```

Each stage is a plain function over a list of `Item`s, so you can import
the pieces and build your own pipeline:

```python
from signal_sift.sources import fetch_hackernews
from signal_sift.dedupe import dedupe
from signal_sift.scoring import build_scorer, score_items
from signal_sift.briefing import render_briefing

items = dedupe(fetch_hackernews(30))
ranked = score_items(items, build_scorer("keyword"))
print(render_briefing(ranked[:10]))
```

## Tests

```bash
python3 -m unittest discover -s tests
```

No network access in tests; feed parsing is covered by fixtures.

## Roadmap

- More sources: Reddit, Lobsters, arXiv listings.
- Two-stage scoring in one run (cheap filter, then Jev on the shortlist).
- Seen-item ledger so repeat runs only brief what is new.
- HTML output alongside Markdown.
- Per-source score calibration from your own keep/drop decisions.

## License

MIT. See [LICENSE](LICENSE).
