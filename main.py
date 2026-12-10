#!/usr/bin/env python3
"""AI News Digest — a Grok-powered daily briefing from RSS/Atom feeds.

The tool fetches technology and AI stories from a small set of public
RSS/Atom feeds and, when an xAI API key is configured, asks Grok to turn
them into a concise daily Markdown briefing with links to the originals.

Design notes:

* **Standard library only.** No third-party packages are required, so the
  tool runs immediately after cloning the repository.
* **Graceful degradation.** Without an API key (or with ``--demo``) the
  tool prints a clean, grouped headline listing instead of failing. If a
  Grok request fails, it warns and falls back to the same listing.
* **Grounded generation.** The prompt sent to Grok contains only the
  fetched titles and feed summaries, and instructs the model not to invent
  details beyond them.

Examples:
    python main.py
    python main.py --limit 3 --output digest.md
    XAI_API_KEY=... python main.py --model grok-4
"""

from __future__ import annotations

import argparse
import datetime as _dt
import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

API_URL = "https://api.x.ai/v1/chat/completions"
DEFAULT_MODEL = "grok-4"
USER_AGENT = "ai-news-digest/1.0 (+https://github.com/)"

#: Default public feeds as ``(display name, feed URL)`` pairs. Replace or
#: extend this list to follow other RSS/Atom sources.
DEFAULT_FEEDS: tuple[tuple[str, str], ...] = (
    ("Hacker News", "https://news.ycombinator.com/rss"),
    ("MIT Technology Review", "https://www.technologyreview.com/feed/"),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
)

MAX_SUMMARY_CHARS = 700
MAX_EXCERPT_CHARS = 220


# ---------------------------------------------------------------------------
# Data model and errors
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Article:
    """A normalized news item from an RSS or Atom feed."""

    title: str
    source: str
    link: str
    summary: str = ""
    published: str = ""


class FeedError(RuntimeError):
    """Raised when a feed cannot be downloaded or parsed."""


class GrokError(RuntimeError):
    """Raised when the Grok API request cannot be completed."""


def log(message: str) -> None:
    """Write a diagnostic message to stderr.

    stdout is reserved for the digest itself so the tool composes cleanly
    with pipes and file redirection.
    """

    print(message, file=sys.stderr)


def log_warning(message: str) -> None:
    """Write a warning to stderr (see :func:`log`)."""

    log(f"Warning: {message}")


# ---------------------------------------------------------------------------
# Feed parsing
# ---------------------------------------------------------------------------


def local_name(tag: str) -> str:
    """Return an XML tag name without its namespace."""

    return tag.rsplit("}", 1)[-1].lower()


def clean_text(value: str) -> str:
    """Strip simple HTML, unescape entities, and normalize whitespace."""

    without_tags = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(without_tags)).strip()


def child_text(element: ET.Element, names: Iterable[str]) -> str:
    """Return the text of the first matching direct child element."""

    wanted = {name.lower() for name in names}
    for child in element:
        if local_name(child.tag) in wanted:
            return clean_text("".join(child.itertext()))
    return ""


def atom_link(entry: ET.Element) -> str:
    """Extract the preferred article URL from an Atom entry."""

    fallback = ""
    for child in entry:
        if local_name(child.tag) != "link":
            continue
        href = child.attrib.get("href", "").strip()
        rel = child.attrib.get("rel", "alternate")
        if href and rel == "alternate":
            return href
        if href and not fallback:
            fallback = href
    return fallback


def parse_feed(xml_bytes: bytes, source: str) -> list[Article]:
    """Parse RSS 2.0 or Atom XML into :class:`Article` objects.

    Raises:
        FeedError: If the XML is invalid or contains no usable articles.
    """

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise FeedError(f"{source}: invalid feed XML ({exc})") from exc

    articles: list[Article] = []

    # RSS items and Atom entries can be found without depending on a
    # specific namespace or an exact document depth.
    for element in root.iter():
        kind = local_name(element.tag)
        if kind not in {"item", "entry"}:
            continue

        title = child_text(element, ("title",))
        if kind == "item":
            link = child_text(element, ("link", "guid"))
        else:
            link = atom_link(element) or child_text(element, ("id",))
        if not title or not link:
            continue

        summary = child_text(element, ("description", "summary", "content"))
        if summary.lower() == "comments":
            # Hacker News uses the RSS description for its comments link;
            # it is navigation text rather than an article summary.
            summary = ""
        published = child_text(element, ("pubdate", "published", "updated", "date"))
        articles.append(
            Article(
                title=title,
                source=source,
                link=link,
                summary=summary[:MAX_SUMMARY_CHARS],
                published=published,
            )
        )

    if not articles:
        raise FeedError(f"{source}: no usable articles found in feed")
    return articles


def fetch_feed(source: str, url: str, timeout: int) -> list[Article]:
    """Download and parse one feed.

    Raises:
        FeedError: If the download fails or the payload cannot be parsed.
    """

    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
    except (urllib.error.URLError, TimeoutError) as exc:
        raise FeedError(f"{source}: download failed ({exc})") from exc
    return parse_feed(payload, source)


# ---------------------------------------------------------------------------
# Collection and de-duplication
# ---------------------------------------------------------------------------


def article_identity(article: Article) -> str:
    """Return the stable identity used to de-duplicate an article."""

    return article.link or article.title


def dedupe_articles(articles: Iterable[Article]) -> list[Article]:
    """Remove duplicate articles, preserving first-seen order."""

    seen: set[str] = set()
    unique: list[Article] = []
    for article in articles:
        identity = article_identity(article)
        if identity in seen:
            continue
        seen.add(identity)
        unique.append(article)
    return unique


def collect_articles(limit: int, timeout: int) -> tuple[list[Article], list[str]]:
    """Collect up to ``limit`` unique articles from each configured feed.

    Returns a ``(articles, warnings)`` pair: feeds that fail are skipped
    and reported as warning strings instead of aborting the whole run.
    """

    articles: list[Article] = []
    warnings: list[str] = []
    seen: set[str] = set()

    for source, url in DEFAULT_FEEDS:
        try:
            feed_articles = fetch_feed(source, url, timeout)
        except FeedError as exc:
            warnings.append(str(exc))
            continue

        added = 0
        for article in dedupe_articles(feed_articles):
            identity = article_identity(article)
            if identity in seen:
                continue
            seen.add(identity)
            articles.append(article)
            added += 1
            if added >= limit:
                break

    return articles, warnings


# ---------------------------------------------------------------------------
# Rendering (fallback listing)
# ---------------------------------------------------------------------------


def today_label() -> str:
    """Return today's date in ISO format."""

    return _dt.date.today().isoformat()


def group_by_source(articles: Sequence[Article]) -> list[tuple[str, list[Article]]]:
    """Group articles by source, preserving first-seen source order."""

    groups: dict[str, list[Article]] = {}
    for article in articles:
        groups.setdefault(article.source, []).append(article)
    return list(groups.items())


def render_listing(articles: list[Article], *, demo: bool, lang: str) -> str:
    """Render a grouped, numbered Markdown listing of the articles.

    This is the output used in demo mode and as the fallback when the
    Grok API is unavailable.
    """

    if lang == "en":
        heading = "AI & Technology News Digest"
        demo_note = (
            "> Demo mode: `XAI_API_KEY` is not configured, so this output "
            "lists the fetched headlines without Grok summarization."
        )
        source_label = "Source"
    else:
        heading = "AI 与科技新闻每日简报"
        demo_note = (
            "> 演示模式：未配置 `XAI_API_KEY`，以下仅列出抓取到的新闻标题，"
            "不会调用 Grok 生成摘要。"
        )
        source_label = "来源"

    groups = group_by_source(articles)
    if lang == "en":
        count_line = f"*{len(articles)} stories from {len(groups)} sources*"
    else:
        count_line = f"*共 {len(articles)} 条 · 来自 {len(groups)} 个来源*"

    lines = [f"# {heading} · {today_label()}", ""]
    if demo:
        lines.extend([demo_note, ""])
    lines.extend([count_line, ""])

    for source, items in groups:
        lines.extend([f"## {source}", ""])
        for index, article in enumerate(items, start=1):
            lines.append(f"{index}. [{article.title}]({article.link})")
            meta = [f"{source_label}: {article.source}"]
            if article.published:
                meta.append(article.published)
            lines.append(f"   - {' · '.join(meta)}")
            if article.summary:
                lines.append(f"   - {article.summary[:MAX_EXCERPT_CHARS]}")
        lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Grok API
# ---------------------------------------------------------------------------


def build_prompt(articles: list[Article], lang: str) -> str:
    """Build a grounded prompt that restricts Grok to the fetched articles."""

    items = []
    for index, article in enumerate(articles, start=1):
        items.append(
            "\n".join(
                [
                    f"[{index}] {article.title}",
                    f"Source: {article.source}",
                    f"URL: {article.link}",
                    f"Published: {article.published or 'unknown'}",
                    f"Feed summary: {article.summary or 'not provided'}",
                ]
            )
        )

    if lang == "en":
        instruction = (
            "Create a concise daily AI and technology briefing in English "
            "Markdown from the articles below. Use only facts present in the "
            "provided titles and feed summaries; do not invent details. Group "
            "related stories, explain why each important item matters, and "
            "include Markdown links to the original articles."
        )
    else:
        instruction = (
            "请只根据下面提供的新闻标题和 RSS 摘要，用中文生成一份简洁的"
            "每日 AI 与科技简报（Markdown）。不要编造原文没有的信息；请合并"
            "相关新闻，说明重要性，并为每条重要新闻附上原文 Markdown 链接。"
        )
    return instruction + "\n\n" + "\n\n".join(items)


def call_grok(
    api_key: str,
    model: str,
    articles: list[Article],
    lang: str,
    timeout: int,
) -> str:
    """Call xAI's OpenAI-compatible chat completions endpoint.

    Raises:
        GrokError: On HTTP errors, network failures, or malformed
            responses, so the caller can fall back to the listing.
    """

    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": "You are a careful technology news editor.",
            },
            {"role": "user", "content": build_prompt(articles, lang)},
        ],
        "temperature": 0.3,
    }
    request = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:500]
        raise GrokError(f"Grok API returned HTTP {exc.code}: {body}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise GrokError(f"Grok API request failed: {exc}") from exc

    try:
        content = data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise GrokError("Grok API returned an unexpected response format") from exc
    if not content:
        raise GrokError("Grok API returned an empty response")
    return content


def append_source_index(content: str, articles: list[Article], lang: str) -> str:
    """Append all source links in case the generated briefing omits one."""

    heading = "## Source index" if lang == "en" else "## 新闻来源"
    lines = [content.rstrip(), "", heading, ""]
    for article in articles:
        lines.append(f"- [{article.title}]({article.link}) — {article.source}")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def load_dotenv(path: Path) -> None:
    """Load simple ``KEY=VALUE`` pairs from a local ``.env`` file.

    Existing environment variables take precedence. This small helper
    avoids a third-party dependency while making local development
    convenient.
    """

    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""

    parser = argparse.ArgumentParser(
        description="Fetch AI/tech RSS feeds and generate a Grok-powered digest."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="maximum articles to take from each feed (default: 5)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="write the Markdown digest to this file instead of stdout",
    )
    parser.add_argument(
        "--lang",
        choices=("zh", "en"),
        default="zh",
        help="digest language (default: zh)",
    )
    parser.add_argument(
        "--model",
        default=os.getenv("XAI_MODEL", DEFAULT_MODEL),
        help=f"xAI model name (default: {DEFAULT_MODEL} or XAI_MODEL)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="network timeout in seconds (default: 30)",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="force headline-list mode even if XAI_API_KEY is configured",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Entry point. Returns a process exit code."""

    load_dotenv(Path(__file__).with_name(".env"))
    args = parse_args(argv)

    if args.limit < 1:
        log("Error: --limit must be at least 1")
        return 2

    articles, warnings = collect_articles(args.limit, args.timeout)
    for warning in warnings:
        log_warning(warning)

    if not articles:
        log("Error: all configured feeds failed; no digest was generated.")
        return 2

    api_key = os.getenv("XAI_API_KEY", "").strip()
    if args.demo or not api_key:
        if not args.demo:
            log("提示：未检测到 XAI_API_KEY，已进入演示模式。")
        output = render_listing(articles, demo=True, lang=args.lang)
    else:
        try:
            generated = call_grok(api_key, args.model, articles, args.lang, args.timeout)
            output = append_source_index(generated, articles, args.lang)
        except GrokError as exc:
            log_warning(str(exc))
            log("已回退到新闻标题列表。")
            output = render_listing(articles, demo=False, lang=args.lang)

    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(output, encoding="utf-8")
        log(f"Wrote digest to {args.output}")
    else:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
