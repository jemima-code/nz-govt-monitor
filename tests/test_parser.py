"""Test: the parser finds 12 complete items in a fixed saved copy of the PSC News page.

Run from the project folder:
    .venv\\Scripts\\python -m unittest discover -s tests -v

The saved copy (fixtures/psc-news-2026-12-09.html) never changes, so if this
test fails, the parser code or the psc-news settings have changed, not the site.
"""

import sys
import unittest
from pathlib import Path

# Let this file find monitor.py, which sits one folder up.
PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

import monitor  # noqa: E402

FIXTURE = PROJECT_DIR / "tests" / "fixtures" / "psc-news-2026-12-09.html"
CLEAN_LINK_START = "https://www.publicservice.govt.nz/news/"


class ParserTest(unittest.TestCase):

    def test_finds_12_complete_items(self):
        source = monitor.load_source("psc-news")
        items = monitor.parse_page(FIXTURE.read_bytes(), source)["items"]

        self.assertEqual(len(items), 12, "expected 12 items on the saved page")

        for number, item in enumerate(items, start=1):
            # subTest reports every bad item, not just the first one.
            with self.subTest(item=number):
                self.assertIsNotNone(monitor.parse_date(item["date"], source),
                                     f"date {item['date']!r} doesn't parse")
                self.assertTrue(item["headline"].strip(), "headline is blank")
                self.assertTrue(item["raw_link"], "raw link is missing")
                self.assertTrue(item["clean_link"].startswith(CLEAN_LINK_START),
                                f"clean link {item['clean_link']!r} looks wrong")
                self.assertNotIn("?", item["clean_link"],
                                 "clean link still has a query string")


if __name__ == "__main__":
    unittest.main()
