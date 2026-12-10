"""Unit tests for ai-news-digest.

These tests cover the pure, offline parts of the tool — feed parsing,
text cleaning, de-duplication, grouping, and rendering — so they run
anywhere without network access or an API key:

    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import main  # noqa: E402  (path setup must happen before the import)

RSS_SAMPLE = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Example Tech</title>
    <item>
      <title>First &amp; Foremost</title>
      <link>https://example.com/first</link>
      <description>&lt;p&gt;A short summary.&lt;/p&gt;</description>
      <pubDate>Wed, 10 Dec 2026 08:00:00 +0000</pubDate>
    </item>
    <item>
      <title>Second Story</title>
      <link>https://example.com/second</link>
      <description>Another summary.</description>
      <pubDate>Wed, 10 Dec 2026 09:00:00 +0000</pubDate>
    </item>
    <item>
      <title>Missing Link</title>
      <description>Items without a link are skipped.</description>
    </item>
  </channel>
</rss>
"""

ATOM_SAMPLE = b"""<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Example Atom</title>
  <entry>
    <title>Atom Entry</title>
    <link rel="alternate" href="https://example.com/atom-entry" />
    <summary>Atom summary text.</summary>
    <published>2026-12-10T08:00:00Z</published>
  </entry>
</feed>
"""


def make_article(title: str, link: str, source: str = "Example") -> main.Article:
    return main.Article(title=title, source=source, link=link)


class CleanTextTests(unittest.TestCase):
    def test_strips_html_and_unescapes_entities(self) -> None:
        self.assertEqual(main.clean_text("<p>Fish &amp; Chips</p>"), "Fish & Chips")

    def test_normalizes_whitespace(self) -> None:
        self.assertEqual(main.clean_text("  a \n\t b  "), "a b")

    def test_empty_input(self) -> None:
        self.assertEqual(main.clean_text(""), "")


class ParseFeedTests(unittest.TestCase):
    def test_parses_rss_items(self) -> None:
        articles = main.parse_feed(RSS_SAMPLE, "Example Tech")
        self.assertEqual(len(articles), 2)
        self.assertEqual(articles[0].title, "First & Foremost")
        self.assertEqual(articles[0].link, "https://example.com/first")
        self.assertEqual(articles[0].summary, "A short summary.")
        self.assertEqual(articles[0].source, "Example Tech")

    def test_parses_atom_entries(self) -> None:
        articles = main.parse_feed(ATOM_SAMPLE, "Example Atom")
        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0].title, "Atom Entry")
        self.assertEqual(articles[0].link, "https://example.com/atom-entry")

    def test_invalid_xml_raises_feed_error(self) -> None:
        with self.assertRaises(main.FeedError):
            main.parse_feed(b"<rss><channel><item>", "Broken")

    def test_feed_without_items_raises_feed_error(self) -> None:
        with self.assertRaises(main.FeedError):
            main.parse_feed(b"<rss version='2.0'><channel></channel></rss>", "Empty")

    def test_non_feed_xml_raises_feed_error(self) -> None:
        with self.assertRaises(main.FeedError):
            main.parse_feed(b"<html><body>not a feed</body></html>", "Web Page")


class DedupeTests(unittest.TestCase):
    def test_removes_duplicate_links_preserving_order(self) -> None:
        articles = [
            make_article("One", "https://example.com/1"),
            make_article("Two", "https://example.com/2"),
            make_article("One Again", "https://example.com/1"),
        ]
        unique = main.dedupe_articles(articles)
        self.assertEqual([a.title for a in unique], ["One", "Two"])

    def test_falls_back_to_title_when_link_missing(self) -> None:
        articles = [
            make_article("Same Title", ""),
            make_article("Same Title", ""),
            make_article("Other Title", ""),
        ]
        self.assertEqual(len(main.dedupe_articles(articles)), 2)

    def test_empty_input(self) -> None:
        self.assertEqual(main.dedupe_articles([]), [])


class GroupAndRenderTests(unittest.TestCase):
    def test_group_by_source_preserves_order(self) -> None:
        articles = [
            make_article("A1", "https://example.com/a1", source="Alpha"),
            make_article("B1", "https://example.com/b1", source="Beta"),
            make_article("A2", "https://example.com/a2", source="Alpha"),
        ]
        groups = main.group_by_source(articles)
        self.assertEqual([name for name, _ in groups], ["Alpha", "Beta"])
        self.assertEqual(len(groups[0][1]), 2)

    def test_render_listing_groups_and_numbers_items(self) -> None:
        articles = [
            make_article("First", "https://example.com/1", source="Alpha"),
            make_article("Second", "https://example.com/2", source="Alpha"),
        ]
        output = main.render_listing(articles, demo=True, lang="en")
        self.assertIn("## Alpha", output)
        self.assertIn("1. [First](https://example.com/1)", output)
        self.assertIn("2. [Second](https://example.com/2)", output)
        self.assertIn("Demo mode", output)

    def test_render_listing_chinese_labels(self) -> None:
        articles = [make_article("标题", "https://example.com/1", source="来源甲")]
        output = main.render_listing(articles, demo=True, lang="zh")
        self.assertIn("演示模式", output)
        self.assertIn("来源: 来源甲", output)


class BuildPromptTests(unittest.TestCase):
    def test_prompt_contains_articles_and_constraints(self) -> None:
        articles = [make_article("Big News", "https://example.com/big")]
        prompt = main.build_prompt(articles, "en")
        self.assertIn("Big News", prompt)
        self.assertIn("https://example.com/big", prompt)
        self.assertIn("do not invent", prompt)


if __name__ == "__main__":
    unittest.main()
