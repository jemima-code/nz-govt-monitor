"""PSC News monitor.

Build step 6: one run fetches the PSC News listing once, saves it exactly as
received, picks out the news items, works out which are new, runs the health
checks H1 to H10, records the run, and rebuilds the Atom feed.

Run it with --saved to use the copy already saved: nothing is fetched and
nothing is written, so it is safe for trying things out.
If any health check fails, the script ends with an error naming each failure.
H9 can be snoozed by putting a date in data/psc-news/h9-snooze.txt.
"""

import csv
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

# The exact address to fetch. Never "tidy" it: in testing, small changes to
# the address changed what the site served.
NEWS_URL = "https://www.publicservice.govt.nz/news"

# Tells the site who is visiting and where to find out more, as a courtesy.
USER_AGENT = "nz-govt-monitor (https://github.com/jemima-code/nz-govt-monitor)"

# Give up if the site has not answered within this many seconds, so a stuck
# connection ends in an error instead of hanging forever.
TIMEOUT_SECONDS = 30

# Work out paths from where this file lives, not from wherever the command
# happens to be run, so the page is always saved inside the project.
PROJECT_DIR = Path(__file__).resolve().parent
DATA_DIR = PROJECT_DIR / "data" / "psc-news"
SAVE_PATH = DATA_DIR / "latest.html"      # the page, exactly as received
ITEMS_PATH = DATA_DIR / "items.json"      # this run's items
SEEN_PATH = DATA_DIR / "seen.json"        # every item ever seen
RUNS_PATH = DATA_DIR / "runs.csv"         # the run log: one line per run
SNOOZE_PATH = DATA_DIR / "h9-snooze.txt"  # Jem's snooze date for H9

# The feed Jem reads in Inoreader, and its public address on GitHub.
FEED_PATH = PROJECT_DIR / "feed" / "psc-news.xml"
FEED_URL = ("https://raw.githubusercontent.com/jemima-code/nz-govt-monitor/"
            "main/feed/psc-news.xml")
FEED_SIZE = 50  # the newest 50 items go in the feed

# The run log's columns, in order.
RUN_LOG_COLUMNS = ["run_time_utc", "result", "item_count", "total_count",
                   "new_items", "failed_checks"]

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
# Remembering: this run's items, every item ever seen, and the run log
# ---------------------------------------------------------------------------

def utc_now():
    """The current time in UTC, to the second.

    The scheduled run at 02:17 UTC is 2:17-3:17pm in New Zealand on the same
    calendar day, so its UTC date matches the NZ date. (A manual run on a NZ
    morning gets the previous day's date, which only makes H9 one weekday
    more lenient.)
    """
    return datetime.now(timezone.utc).replace(microsecond=0)


def write_json(path, data):
    """Write data as indented, readable JSON.

    ensure_ascii=False keeps characters such as the curly apostrophe as they
    are, instead of turning them into codes like \\u2019.
    """
    text = json.dumps(data, indent=2, ensure_ascii=False)
    path.write_text(text + "\n", encoding="utf-8")


def load_seen():
    """Return every item seen so far, keyed by clean link ({} before the first run)."""
    if not SEEN_PATH.exists():
        return {}
    return json.loads(SEEN_PATH.read_text(encoding="utf-8"))


def find_new_items(items, seen):
    """Return the items whose clean link has never been seen, in page order.

    Comparing clean links, not raw ones, means a changed tracking code can't
    make an old item look new.
    """
    new_items = []
    for item in items:
        link = item["clean_link"]
        already_found = any(new["clean_link"] == link for new in new_items)
        # An item with no link can't be tracked; H4 reports it.
        if link and link not in seen and not already_found:
            new_items.append(item)
    return new_items


def add_to_seen(seen, new_items, run_time):
    """Add new items to the seen list, stamped with this run's time.

    The date, headline and categories are kept as first seen, because the
    feed needs them for items no longer on the page.
    """
    for item in new_items:
        seen[item["clean_link"]] = {
            "first_seen_utc": run_time,
            "date": item["date"],
            "headline": item["headline"],
            "categories": item["categories"],
            "raw_link": item["raw_link"],
        }


def last_logged_total():
    """Return the total count from the most recent logged run that had one."""
    if not RUNS_PATH.exists():
        return None
    with RUNS_PATH.open(newline="", encoding="utf-8") as file:
        totals = [row["total_count"] for row in csv.DictReader(file)
                  if row["total_count"]]
    if not totals:
        return None
    return int(totals[-1])


def append_run(run_time, results, page, new_items):
    """Add one line to the run log, creating the file with a header if needed."""
    failed = [check["check"] for check in results if check["status"] == "fail"]
    row = {
        "run_time_utc": run_time,
        "result": "fail" if failed else "pass",
        "item_count": len(page["items"]),
        "total_count": "" if page["total"] is None else page["total"],
        "new_items": len(new_items),
        "failed_checks": " ".join(failed),
    }
    is_new_file = not RUNS_PATH.exists()
    with RUNS_PATH.open("a", newline="", encoding="utf-8") as file:
        # "\n" line endings, so the file is identical on Windows and on GitHub.
        writer = csv.DictWriter(file, fieldnames=RUN_LOG_COLUMNS, lineterminator="\n")
        if is_new_file:
            writer.writeheader()
        writer.writerow(row)


# ---------------------------------------------------------------------------
# The feed: an Atom file of the newest items, for a feed reader
# ---------------------------------------------------------------------------

def newest_seen(seen, count):
    """Return up to `count` seen items as (clean link, details) pairs, newest first.

    Newest means most recently first seen. Items first seen in the same run
    keep the site's own date order, newest first.
    """
    def sort_key(pair):
        details = pair[1]
        return (details["first_seen_utc"], parse_date(details["date"]) or date.min)
    return sorted(seen.items(), key=sort_key, reverse=True)[:count]


def entry_summary(details):
    """One line for a feed entry: categories, the site's date, first-seen time."""
    categories = ", ".join(details["categories"]) or "none"
    first_seen = details["first_seen_utc"].replace("T", " ").replace("Z", " UTC")
    return (f"Categories: {categories}. Date on site: {details['date']}. "
            f"First seen by the monitor: {first_seen}.")


def build_feed(seen):
    """Build the Atom feed of the newest FEED_SIZE items, as XML text."""
    entries = newest_seen(seen, FEED_SIZE)

    feed = ET.Element("feed", xmlns="http://www.w3.org/2005/Atom")
    ET.SubElement(feed, "title").text = "PSC News (nz-govt-monitor)"
    ET.SubElement(feed, "subtitle").text = (
        "New items on the Public Service Commission's news page, "
        "as first seen by nz-govt-monitor.")
    ET.SubElement(feed, "id").text = FEED_URL
    ET.SubElement(feed, "link", rel="self", href=FEED_URL)
    ET.SubElement(feed, "link", rel="alternate", href=NEWS_URL)
    # The newest first-seen time, not the run time, so the file only changes
    # when there is something new. (Before anything is seen, a fixed old date.)
    newest_time = entries[0][1]["first_seen_utc"] if entries else "1970-01-01T00:00:00Z"
    ET.SubElement(feed, "updated").text = newest_time
    author = ET.SubElement(feed, "author")
    ET.SubElement(author, "name").text = "nz-govt-monitor"

    for link, details in entries:
        entry = ET.SubElement(feed, "entry")
        # The clean link is the entry's permanent id, so a changed tracking
        # code can never make the feed reader show an item twice.
        ET.SubElement(entry, "id").text = link
        ET.SubElement(entry, "title").text = details["headline"]
        ET.SubElement(entry, "link", rel="alternate", href=link)
        ET.SubElement(entry, "updated").text = details["first_seen_utc"]
        ET.SubElement(entry, "summary").text = entry_summary(details)

    ET.indent(feed)  # one tag per line, so changes are easy to read in Git
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            + ET.tostring(feed, encoding="unicode") + "\n")


def write_feed(seen):
    FEED_PATH.parent.mkdir(parents=True, exist_ok=True)
    FEED_PATH.write_text(build_feed(seen), encoding="utf-8", newline="\n")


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


def check_total_vs_new(total, previous_total, new_count):
    """H10: if the site's total went up, the monitor found at least one new item.

    Catches a monitor that has stopped seeing new items even though the site
    says it has published. Added at Jem's request, beyond the original brief.
    Rare false alarm: an item added with an old date, deep in the archive.
    """
    if total is None or previous_total is None:
        return skipped("H10", "no total to compare with the last run")
    if total > previous_total and new_count == 0:
        return result("H10", False,
                      f"total rose from {previous_total} to {total} "
                      "but no new items were found")
    return result("H10", True,
                  f"total {previous_total} -> {total}, {new_count} new item(s)")


def run_checks(page, response, previous_total, new_count, today):
    """Run every check and return the results in order H1 to H10."""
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
        check_total_vs_new(page["total"], previous_total, new_count),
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


def print_new_items(new_items):
    print()
    print(len(new_items), "new item(s) not seen before")
    for item in new_items:
        print(f"   {item['date']}  {item['headline']}")


def print_results(results):
    print()
    print("Health checks")
    for check in results:
        print(f"  {check['status'].upper():<4}  {check['check']}  {check['note']}")


# ---------------------------------------------------------------------------
# A run
# ---------------------------------------------------------------------------

def run_monitor(response, now, write_files):
    """Everything after the fetch: read the page, find new items, check, record.

    Returns the failed checks. With write_files False (the --saved option)
    nothing is written, so trying things out can't alter the record.
    """
    run_time = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    # Always parse the saved file, so what is parsed is exactly what is recorded.
    page = parse_page(SAVE_PATH.read_bytes())
    print_items(page["items"])

    seen = load_seen()
    new_items = find_new_items(page["items"], seen)
    print_new_items(new_items)

    results = run_checks(page, response, last_logged_total(),
                         len(new_items), now.date())
    print_results(results)

    if write_files:
        # Record everything, even when a check failed, so there is evidence.
        write_json(ITEMS_PATH, page["items"])
        add_to_seen(seen, new_items, run_time)
        write_json(SEEN_PATH, seen)
        write_feed(seen)
        append_run(run_time, results, page, new_items)

    return [check for check in results if check["status"] == "fail"]


def main():
    now = utc_now()
    if "--saved" in sys.argv:
        # Re-use the copy from an earlier run; do not contact the site.
        response = None
        write_files = False
        print("Using the saved copy, without fetching or writing anything:", SAVE_PATH)
    else:
        response = fetch_page()
        # Save whatever came back, even an error page, so there is evidence.
        save_page(response)
        write_files = True
        print("Requested:   ", NEWS_URL)
        print("Fetched from:", response.url)
        print("HTTP status: ", response.status_code)
        print("Saved", len(response.content), "bytes to", SAVE_PATH)

    failures = run_monitor(response, now, write_files)
    if failures:
        # Ending with an error is what will make the GitHub job fail and email.
        names = "; ".join(f"{check['check']} {check['note']}" for check in failures)
        sys.exit("FAILED: " + names)


if __name__ == "__main__":
    main()
