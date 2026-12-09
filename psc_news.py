"""PSC News monitor.

Build step 3: fetch the PSC News listing once, save it exactly as received,
then pick out the news items and print them.
Checks, the seen-items list and the feed come in later steps.

Run it with --saved to skip the fetch and use the copy already saved.
"""

import sys
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

# The exact address to fetch. Never "tidy" it: in testing, small changes to
# the address changed what the site served.
NEWS_URL = "https://www.publicservice.govt.nz/news"

# Tells the site who is visiting and where to find out more, as a courtesy.
USER_AGENT = "psc-monitor (https://github.com/jemima-code/psc-monitor)"

# Give up if the site has not answered within this many seconds, so a stuck
# connection ends in an error instead of hanging forever.
TIMEOUT_SECONDS = 30

# Work out paths from where this file lives, not from wherever the command
# happens to be run, so the page is always saved inside the project.
PROJECT_DIR = Path(__file__).resolve().parent
SAVE_PATH = PROJECT_DIR / "data" / "psc-news" / "latest.html"

# Where each part of a news item sits in the page. Evidence for each, from
# the saved copy of 9 Dec 2026:
#   ITEM_SELECTOR      <ul class="tiles tiles--image"> holds one <li> per item,
#                      each wrapping <a href="/news/..." class="tile tile--image">
#   DATE_SELECTOR      <span class="tile__date">17 November 2026</span>
#   HEADLINE_SELECTOR  <span class="tile__header">...</span>
#   CATEGORY_SELECTOR  <span class="tile__tags-tag">Appointments</span>,
#                      zero or more per item
ITEM_SELECTOR = "ul.tiles > li > a.tile"
DATE_SELECTOR = ".tile__date"
HEADLINE_SELECTOR = ".tile__header"
CATEGORY_SELECTOR = ".tile__tags-tag"


def fetch_page():
    """Make the one request for this run and return the site's response."""
    return requests.get(
        NEWS_URL,
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT_SECONDS,
    )


def save_page(response):
    """Save the page's bytes unchanged. Git keeps every earlier version."""
    SAVE_PATH.parent.mkdir(parents=True, exist_ok=True)
    SAVE_PATH.write_bytes(response.content)


def parse_items(html):
    """Pick out every news item on the page, in the order the page lists them."""
    page = BeautifulSoup(html, "html.parser")
    return [parse_item(tile) for tile in page.select(ITEM_SELECTOR)]


def parse_item(tile):
    """Pull the parts out of one item. Text is kept exactly as the page has it."""
    raw_link = tile.get("href", "")
    return {
        "date": text_of(tile, DATE_SELECTOR),
        "headline": text_of(tile, HEADLINE_SELECTOR),
        "categories": [tag.get_text() for tag in tile.select(CATEGORY_SELECTOR)],
        "raw_link": raw_link,
        "clean_link": clean_link(raw_link),
    }


def text_of(tile, selector):
    """Return the text of the first matching part, or "" if it is missing.

    A missing part is left empty rather than guessed, so the health checks
    (step 4) can spot it.
    """
    element = tile.select_one(selector)
    if element is None:
        return ""
    return element.get_text()


def clean_link(raw_link):
    """Turn a link as written on the page into a full address with no query string.

    The query string (anything after "?") can carry tracking codes that change,
    which would make an old item look new. This applies to item links only,
    never to NEWS_URL.
    """
    if not raw_link:
        return ""
    # The page writes links like "/news/..."; add the site's address in front.
    full_link = urljoin(NEWS_URL, raw_link)
    return urlsplit(full_link)._replace(query="").geturl()


def print_items(items):
    """Print the items so they can be compared with the live site by eye."""
    print()
    print(len(items), "items found")
    for number, item in enumerate(items, start=1):
        categories = ", ".join(item["categories"]) or "(none)"
        print()
        # Quotes around the headline show any spaces at its start or end.
        print(f"{number}. {item['date']}")
        print(f'   "{item["headline"]}"')
        print(f"   Categories: {categories}")
        print(f"   Raw link:   {item['raw_link']}")
        print(f"   Clean link: {item['clean_link']}")


def main():
    if "--saved" in sys.argv:
        # Re-use the copy from an earlier run; do not contact the site.
        print("Using the saved copy, without fetching:", SAVE_PATH)
    else:
        response = fetch_page()
        # Save whatever came back, even an error page, so there is evidence.
        # Judging whether the response is good is the health checks' job.
        save_page(response)
        print("Requested:   ", NEWS_URL)
        print("Fetched from:", response.url)
        print("HTTP status: ", response.status_code)
        print("Saved", len(response.content), "bytes to", SAVE_PATH)

    # Always parse the saved file, so what is parsed is exactly what is recorded.
    items = parse_items(SAVE_PATH.read_bytes())
    print_items(items)


if __name__ == "__main__":
    main()
