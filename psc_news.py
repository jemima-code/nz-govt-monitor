"""PSC News monitor.

Build step 4: fetch the PSC News listing once, save it exactly as received,
pick out the news items, print them, and run the health checks H1 to H9.
H9 can be snoozed by putting a date in data/psc-news/h9-snooze.txt.
The seen-items list, the run log and the feed come in later steps.

Run it with --saved to skip the fetch and use the copy already saved.
If any health check fails, the script ends with an error naming each failure.
"""

import re
import sys
from datetime import date, datetime, timedelta, timezone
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

# Where each part of the page sits. Evidence for each, from the saved copy
# of 9 Dec 2026:
#   ITEM_SELECTOR      <ul class="tiles tiles--image"> holds one <li> per item,
#                      each wrapping <a href="/news/..." class="tile tile--image">
#   DATE_SELECTOR      <span class="tile__date">17 November 2026</span>
#   HEADLINE_SELECTOR  <span class="tile__header">...</span>
#   CATEGORY_SELECTOR  <span class="tile__tags-tag">Appointments</span>,
#                      zero or more per item
#   PAGER_SELECTOR     <div class="pagination"> containing links such as
#                      <a href="/news?start=12" class="pagination__item
#                      pagination__page" title="Go to page 2">
#   TOTAL_SELECTOR     <p class="search-results__heading">
#                      <strong>1 - 12 of 374</strong> results</p>
ITEM_SELECTOR = "ul.tiles > li > a.tile"
DATE_SELECTOR = ".tile__date"
HEADLINE_SELECTOR = ".tile__header"
CATEGORY_SELECTOR = ".tile__tags-tag"
PAGER_SELECTOR = "div.pagination a.pagination__page"
TOTAL_SELECTOR = "p.search-results__heading"

# The site lists 12 items a page. Fewer means something is missing.
EXPECTED_ITEMS = 12

# How the site writes dates, e.g. "03 November 2026".
DATE_FORMAT = "%d %B %Y"

# H9: the newest item may be at most this many weekdays old. Jem's choice on
# 10 Dec 2026, after measuring the whole archive: since 2024, gaps outside
# Christmas reached 18-19 weekdays a few times, and 35 once.
MAX_QUIET_WEEKDAYS = 18

# Where Jem can snooze H9 after checking by hand that it is a quiet spell.
SNOOZE_PATH = PROJECT_DIR / "data" / "psc-news" / "h9-snooze.txt"


# ---------------------------------------------------------------------------
# Fetching and saving
# ---------------------------------------------------------------------------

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


# ---------------------------------------------------------------------------
# Reading the page
# ---------------------------------------------------------------------------

def parse_page(html):
    """Pick out the items, the total count and whether there is a pager."""
    page = BeautifulSoup(html, "html.parser")
    return {
        "items": [parse_item(tile) for tile in page.select(ITEM_SELECTOR)],
        "total": parse_total(page),
        "has_pager": page.select_one(PAGER_SELECTOR) is not None,
    }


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
    can spot it.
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


def parse_total(page):
    """Read the total from text like "1 - 12 of 374 results", or None if missing."""
    heading = page.select_one(TOTAL_SELECTOR)
    if heading is None:
        return None
    # Take the number after "of"; allow commas in case it passes 999.
    match = re.search(r"of\s+([\d,]+)", heading.get_text())
    if match is None:
        return None
    return int(match.group(1).replace(",", ""))


def parse_date(text):
    """Turn a date like "03 November 2026" into a date, or None if it won't parse."""
    try:
        return datetime.strptime(text.strip(), DATE_FORMAT).date()
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Health checks. Each returns a result: pass, fail or skip, with a short note.
# ---------------------------------------------------------------------------

def result(check, passed, note):
    return {"check": check, "status": "pass" if passed else "fail", "note": note}


def skipped(check, note):
    return {"check": check, "status": "skip", "note": note}


def check_status(response):
    """H1: the site answered 200 (OK)."""
    return result("H1", response.status_code == 200,
                  f"HTTP status {response.status_code}")


def check_no_redirect(response):
    """H2: the page came from exactly the address requested, with no redirect."""
    same_address = response.url == NEWS_URL and not response.history
    return result("H2", same_address, f"fetched from {response.url}")


def check_item_count(items):
    """H3: at least 12 items. More than 12 is noted but not a failure."""
    count = len(items)
    if count > EXPECTED_ITEMS:
        return result("H3", True, f"{count} items (more than {EXPECTED_ITEMS}: noted, not failed)")
    return result("H3", count >= EXPECTED_ITEMS, f"{count} items")


def check_items_complete(items):
    """H4: every item has a date that parses, a headline and a link."""
    problems = []
    for number, item in enumerate(items, start=1):
        if parse_date(item["date"]) is None:
            problems.append(f"item {number} date {item['date']!r} won't parse")
        if not item["headline"].strip():
            problems.append(f"item {number} has no headline")
        if not item["raw_link"]:
            problems.append(f"item {number} has no link")
    if problems:
        return result("H4", False, "; ".join(problems))
    return result("H4", True, "every item has a date, headline and link")


def check_pager(has_pager):
    """H5: the pager is there, with at least one link to another page."""
    return result("H5", has_pager, "pager found" if has_pager else "no pager found")


def check_total(total, previous_total):
    """H6: there is a total count, and it has not fallen since the last run."""
    if total is None:
        return result("H6", False, "no total count found")
    if previous_total is None:
        return result("H6", True, f"total {total} (no earlier run to compare with)")
    if total < previous_total:
        return result("H6", False, f"total fell from {previous_total} to {total}")
    return result("H6", True, f"total {total} (last run: {previous_total})")


def check_newest_first(items):
    """H7: dates run newest first. Equal dates side by side are fine."""
    dates = [parse_date(item["date"]) for item in items]
    if None in dates:
        return result("H7", False, "can't check the order: some dates won't parse")
    for number in range(1, len(dates)):
        if dates[number] > dates[number - 1]:
            return result("H7", False,
                          f"item {number + 1} is newer than item {number}")
    return result("H7", True, "newest first")


def check_clean_links(items):
    """H8: no clean link still has a query string."""
    bad = [str(n) for n, item in enumerate(items, start=1) if "?" in item["clean_link"]]
    if bad:
        return result("H8", False, "query string left in item(s) " + ", ".join(bad))
    return result("H8", True, "no query strings in clean links")


def weekdays_since(older, today):
    """Count Monday-to-Friday days after `older`, up to and including `today`.

    Public holidays count as ordinary weekdays.
    """
    count = 0
    day = older + timedelta(days=1)
    while day <= today:
        if day.weekday() < 5:  # 0-4 are Monday to Friday
            count += 1
        day += timedelta(days=1)
    return count


def read_snooze_date():
    """Return the date H9 is snoozed until, or None if it is not snoozed.

    Lines starting with # are notes. Raises ValueError if the file holds
    anything other than one date like 2027-01-05, so a typo makes H9 fail
    loudly instead of quietly switching it off.
    """
    if not SNOOZE_PATH.exists():
        return None
    # "utf-8-sig" also copes with the invisible marker some Windows editors add.
    lines = SNOOZE_PATH.read_text(encoding="utf-8-sig").splitlines()
    entries = [line.strip() for line in lines
               if line.strip() and not line.strip().startswith("#")]
    if not entries:
        return None
    if len(entries) > 1:
        raise ValueError(f"expected one date, found {len(entries)} lines")
    return date.fromisoformat(entries[0])


def check_newest_recent(items, today):
    """H9: the newest item is at most MAX_QUIET_WEEKDAYS weekdays old,
    unless Jem has snoozed this check after confirming a quiet spell."""
    dates = [parse_date(item["date"]) for item in items]
    dates = [d for d in dates if d is not None]
    if not dates:
        return result("H9", False, "can't check: no item dates parse")
    newest = max(dates)
    age = weekdays_since(newest, today)
    age_note = (f"newest item ({newest:%d %b %Y}) is {age} weekdays old "
                f"(limit {MAX_QUIET_WEEKDAYS})")

    try:
        snooze_until = read_snooze_date()
    except ValueError as problem:
        return result("H9", False, f"can't read {SNOOZE_PATH.name}: {problem}")
    if snooze_until is not None and today <= snooze_until:
        return skipped("H9", f"snoozed until {snooze_until:%d %b %Y}; {age_note}")

    if age > MAX_QUIET_WEEKDAYS:
        return result("H9", False,
                      f"{age_note}. This may just be a quiet spell: check "
                      f"{NEWS_URL} by hand, and if so, snooze H9 in "
                      f"data/psc-news/{SNOOZE_PATH.name}")
    return result("H9", True, age_note)


def today_utc():
    """Today's date in UTC.

    The scheduled run at 08:17 UTC is 8:17-9:17pm in New Zealand on the same
    calendar day, so this matches the NZ date. (A manual run on a NZ morning
    may count one weekday fewer, which only makes H9 slightly more lenient.)
    """
    return datetime.now(timezone.utc).date()


def run_checks(page, response, previous_total, today):
    """Run every check and return the results in order H1 to H9."""
    if response is None:
        results = [skipped("H1", "no fetch this run (--saved)"),
                   skipped("H2", "no fetch this run (--saved)")]
    else:
        results = [check_status(response), check_no_redirect(response)]
    results += [
        check_item_count(page["items"]),
        check_items_complete(page["items"]),
        check_pager(page["has_pager"]),
        check_total(page["total"], previous_total),
        check_newest_first(page["items"]),
        check_clean_links(page["items"]),
        check_newest_recent(page["items"], today),
    ]
    return results


# ---------------------------------------------------------------------------
# Printing
# ---------------------------------------------------------------------------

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


def print_results(results):
    print()
    print("Health checks")
    for check in results:
        print(f"  {check['status'].upper():<4}  {check['check']}  {check['note']}")


# ---------------------------------------------------------------------------
# A run
# ---------------------------------------------------------------------------

def main():
    if "--saved" in sys.argv:
        # Re-use the copy from an earlier run; do not contact the site.
        response = None
        print("Using the saved copy, without fetching:", SAVE_PATH)
    else:
        response = fetch_page()
        # Save whatever came back, even an error page, so there is evidence.
        save_page(response)
        print("Requested:   ", NEWS_URL)
        print("Fetched from:", response.url)
        print("HTTP status: ", response.status_code)
        print("Saved", len(response.content), "bytes to", SAVE_PATH)

    # Always parse the saved file, so what is parsed is exactly what is recorded.
    page = parse_page(SAVE_PATH.read_bytes())
    print_items(page["items"])

    # The last run's total will come from the run log (step 5). Until then
    # there is nothing to compare with.
    previous_total = None
    results = run_checks(page, response, previous_total, today_utc())
    print_results(results)

    failures = [check for check in results if check["status"] == "fail"]
    if failures:
        # Ending with an error is what will make the GitHub job fail and email.
        names = "; ".join(f"{check['check']} {check['note']}" for check in failures)
        sys.exit("FAILED: " + names)


if __name__ == "__main__":
    main()
