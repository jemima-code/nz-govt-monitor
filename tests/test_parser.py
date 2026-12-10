"""Tests: each page's parser finds complete items in a fixed saved copy of that page.

Run from the project folder:
    .venv\\Scripts\\python -m unittest discover -s tests -v

The saved copies in fixtures/ never change, so if a test fails, the parser
code or that page's settings have changed, not the site.
"""

import sys
import unittest
from pathlib import Path

# Let this file find monitor.py, which sits one folder up.
PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

import monitor  # noqa: E402

FIXTURES = PROJECT_DIR / "tests" / "fixtures"


def check_items(test, source, items, clean_link_start):
    """Every item has a parsing date, a headline and a sensible clean link."""
    for number, item in enumerate(items, start=1):
        # subTest reports every bad item, not just the first one.
        with test.subTest(item=number):
            test.assertIsNotNone(monitor.parse_date(item["date"], source),
                                 f"date {item['date']!r} doesn't parse")
            test.assertTrue(item["headline"].strip(), "headline is blank")
            test.assertTrue(item["raw_link"], "raw link is missing")
            test.assertTrue(item["clean_link"].startswith(clean_link_start),
                            f"clean link {item['clean_link']!r} looks wrong")
            test.assertNotIn("?", item["clean_link"],
                             "clean link still has a query string")


class PscNewsParserTest(unittest.TestCase):

    def test_finds_12_complete_items(self):
        source = monitor.load_source("psc-news")
        html = (FIXTURES / "psc-news-2026-12-09.html").read_bytes()
        items = monitor.parse_page(html, source)["items"]

        self.assertEqual(len(items), 12, "expected 12 items on the saved page")
        check_items(self, source, items, "https://www.publicservice.govt.nz/news/")


class TreasuryPubsParserTest(unittest.TestCase):

    def test_finds_32_complete_items(self):
        source = monitor.load_source("treasury-pubs")
        html = (FIXTURES / "treasury-pubs-2026-12-10.html").read_bytes()
        page = monitor.parse_page(html, source)
        items = page["items"]

        self.assertEqual(len(items), 32, "expected 32 items on the saved page")
        self.assertEqual(page["total"], 13651, "total count not read correctly")
        self.assertTrue(page["has_pager"], "pager not found")
        check_items(self, source, items, "https://www.treasury.govt.nz/publications/")

        for number, item in enumerate(items, start=1):
            with self.subTest(item=number):
                # Every item on the saved copy has exactly one category and a type.
                self.assertEqual(len(item["categories"]), 1, "expected one category")
                self.assertTrue(item["type"], "type (from the link) is blank")

    def test_extra_fields_word_for_word(self):
        """Spot-check item 2, which has two authors and a "Part of"."""
        source = monitor.load_source("treasury-pubs")
        html = (FIXTURES / "treasury-pubs-2026-12-10.html").read_bytes()
        item = monitor.parse_page(html, source)["items"][1]

        self.assertEqual(item["type"], "cabinet-paper")
        self.assertEqual(item["categories"], ["Official information"])
        # The trailing "|" is the site's own: kept word for word.
        self.assertEqual(item["authors"], ["Office of the Minister of Finance|",
                                           "Office of the Minister for Infrastructure"])
        self.assertEqual(item["part_of"],
                         ["2026 Cabinet material released by Treasury Ministers"])


if __name__ == "__main__":
    unittest.main()
