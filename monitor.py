"""nz-govt-monitor: the one shared tool that watches a listing page.

Each monitored page has a settings file in sources/, named after its ID
(for example sources/psc-news.json). One run handles one page:

    python monitor.py psc-news
    python monitor.py psc-news --saved

A run fetches the page once, saves it exactly as received, picks out the
items, works out which are new, runs the health checks H1 to H10, records the
run, and rebuilds the page's Atom feed. If any check fails, the script ends
with an error naming each failure.

With --saved it uses the copy already saved: nothing is fetched and nothing
is written, so it is safe for trying things out.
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

# The tool's name, used in the User-Agent and the feeds.
TOOL_NAME = "nz-govt-monitor"

# Tells each site who is visiting and where to find out more, as a courtesy.
USER_AGENT = "nz-govt-monitor (https://github.com/jemima-code/nz-govt-monitor)"

# Where the feeds can be read on the web. The page's ID and ".xml" go on the end.
FEED_BASE_URL = "https://raw.githubusercontent.com/jemima-code/nz-govt-monitor/main/feed/"

# Give up if a site has not answered within this many seconds, so a stuck
# connection ends in an error instead of hanging forever.
TIMEOUT_SECONDS = 30

# Work out paths from where this file lives, not from wherever the command
# happens to be run, so files are always saved inside the project.
PROJECT_DIR = Path(__file__).resolve().parent
SOURCES_DIR = PROJECT_DIR / "sources"

# The run log's columns, in order.
RUN_LOG_COLUMNS = ["run_time_utc", "result", "item_count", "total_count",
                   "new_items", "failed_checks"]


# ---------------------------------------------------------------------------
# Settings: everything that differs from one monitored page to another
# ---------------------------------------------------------------------------

def load_source(source_id):
    """Read a page's settings file and add the paths its files live at.

    The ID names everything for that page: its settings file, its data
    folder and its feed.
    """
    settings_path = SOURCES_DIR / f"{source_id}.json"
    if not settings_path.exists():
        known = sorted(path.stem for path in SOURCES_DIR.glob("*.json"))
        sys.exit(f"No settings file {settings_path.name}. Known pages: {', '.join(known)}")
    source = json.loads(settings_path.read_text(encoding="utf-8"))
    source["id"] = source_id

    data_dir = PROJECT_DIR / "data" / source_id
    source["data_dir"] = data_dir
    source["save_path"] = data_dir / "latest.html"       # the page, exactly as received
    source["items_path"] = data_dir / "items.json"       # this run's items
    source["seen_path"] = data_dir / "seen.json"         # every item ever seen
    source["runs_path"] = data_dir / "runs.csv"          # the run log: one line per run
    source["snooze_path"] = data_dir / "h9-snooze.txt"   # Jem's snooze date for H9
    source["feed_path"] = PROJECT_DIR / "feed" / f"{source_id}.xml"
    source["feed_url"] = FEED_BASE_URL + f"{source_id}.xml"
    return source


# ---------------------------------------------------------------------------
# Fetching and saving
# ---------------------------------------------------------------------------

def fetch_page(source):
    """Make the one request for this run and return the site's response.

    The address is used exactly as written in the settings. Never "tidy" it:
    on PSC's site, small changes to the address changed what was served.
    """
    return requests.get(
        source["url"],
        headers={"User-Agent": USER_AGENT},
        timeout=TIMEOUT_SECONDS,
    )


def save_page(source, response):
    """Save the page's bytes unchanged. Git keeps every earlier version."""
    source["save_path"].parent.mkdir(parents=True, exist_ok=True)
    source["save_path"].write_bytes(response.content)


# ---------------------------------------------------------------------------
# Reading the page
# ---------------------------------------------------------------------------

def parse_page(html, source):
    """Pick out the items, the total count and whether there is a pager."""
    page = BeautifulSoup(html, "html.parser")
    selectors = source["selectors"]
    return {
        "items": [parse_item(tile, source) for tile in page.select(selectors["item"])],
        "total": parse_total(page, source),
        "has_pager": page.select_one(selectors["pager"]) is not None,
    }


def parse_item(tile, source):
    """Pull the parts out of one item. Text is kept exactly as the page has it."""
    selectors = source["selectors"]
    raw_link = item_link(tile, source)
    item = {
        "date": text_of(tile, selectors["date"]),
        "headline": text_of(tile, selectors["headline"]),
        "categories": [tag.get_text() for tag in tile.select(selectors["categories"])],
        "raw_link": raw_link,
        "clean_link": clean_link(raw_link, source),
    }
    # Any extra fields this page's settings ask for (none for PSC News).
    for field in source.get("extra_fields", []):
        item[field["key"]] = extra_field_value(tile, raw_link, field)
    return item


def item_link(tile, source):
    """Return the item's link exactly as written on the page.

    On some pages the whole item is the link (PSC News); on others the link
    sits inside the item, and the settings give a "link" selector to find it.
    """
    link_selector = source["selectors"].get("link")
    if link_selector is None:
        return tile.get("href", "")
    link = tile.select_one(link_selector)
    if link is None:
        return ""
    return link.get("href", "")


def extra_field_value(tile, raw_link, field):
    """Return one extra field's value, as the settings describe it.

    Either a selector (a list of every matching part's text, word for word,
    possibly empty), or a part of the item's link: "link_part": 2 takes the
    second part of a path like /publications/oia-response/..., "oia-response".
    """
    if "link_part" in field:
        parts = urlsplit(raw_link).path.split("/")
        number = field["link_part"]
        return parts[number] if len(parts) > number else ""
    return [element.get_text() for element in tile.select(field["selector"])]


def text_of(tile, selector):
    """Return the text of the first matching part, or "" if it is missing.

    A missing part is left empty rather than guessed, so the health checks
    can spot it.
    """
    element = tile.select_one(selector)
    if element is None:
        return ""
    return element.get_text()


def clean_link(raw_link, source):
    """Turn a link as written on the page into a full address with no query string.

    The query string (anything after "?") can carry tracking codes that change,
    which would make an old item look new. This applies to item links only,
    never to the address the page is fetched from.
    """
    if not raw_link:
        return ""
    # Pages write links like "/news/..."; add the site's address in front.
    full_link = urljoin(source["url"], raw_link)
    return urlsplit(full_link)._replace(query="").geturl()


def parse_total(page, source):
    """Read the site's total count, or None if it is missing.

    The settings say where the total sits and which pattern picks the number
    out of its text (for PSC, the number after "of" in "1 - 12 of 374 results").
    """
    heading = page.select_one(source["selectors"]["total"])
    if heading is None:
        return None
    match = re.search(source["total_pattern"], heading.get_text())
    if match is None:
        return None
    # Allow commas in case a total passes 999.
    return int(match.group(1).replace(",", ""))


def parse_date(text, source):
    """Turn a date as the site writes it into a date, or None if it won't parse."""
    try:
        return datetime.strptime(text.strip(), source["date_format"]).date()
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Remembering: this run's items, every item ever seen, and the run log
# ---------------------------------------------------------------------------

def utc_now():
    """The current time in UTC, to the second.

    A scheduled run at 02:17 UTC is 2:17-3:17pm in New Zealand on the same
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


def load_seen(source):
    """Return every item seen so far, keyed by clean link ({} before the first run)."""
    if not source["seen_path"].exists():
        return {}
    return json.loads(source["seen_path"].read_text(encoding="utf-8"))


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


def add_to_seen(seen, new_items, run_time, source):
    """Add new items to the seen list, stamped with this run's time.

    The date, headline, categories and any extra fields are kept as first
    seen, because the feed needs them for items no longer on the page.
    """
    for item in new_items:
        details = {
            "first_seen_utc": run_time,
            "date": item["date"],
            "headline": item["headline"],
            "categories": item["categories"],
            "raw_link": item["raw_link"],
        }
        for field in source.get("extra_fields", []):
            details[field["key"]] = item[field["key"]]
        seen[item["clean_link"]] = details


def last_logged_total(source):
    """Return the total count from the most recent logged run that had one."""
    if not source["runs_path"].exists():
        return None
    with source["runs_path"].open(newline="", encoding="utf-8") as file:
        totals = [row["total_count"] for row in csv.DictReader(file)
                  if row["total_count"]]
    if not totals:
        return None
    return int(totals[-1])


def append_run(source, run_time, results, page, new_items):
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
    runs_path = source["runs_path"]
    is_new_file = not runs_path.exists()
    with runs_path.open("a", newline="", encoding="utf-8") as file:
        # "\n" line endings, so the file is identical on Windows and on GitHub.
        writer = csv.DictWriter(file, fieldnames=RUN_LOG_COLUMNS, lineterminator="\n")
        if is_new_file:
            writer.writeheader()
        writer.writerow(row)


# ---------------------------------------------------------------------------
# The feed: an Atom file of the newest items, for a feed reader
# ---------------------------------------------------------------------------

def newest_seen(seen, count, source):
    """Return up to `count` seen items as (clean link, details) pairs, newest first.

    Newest means most recently first seen. Items first seen in the same run
    keep the site's own date order, newest first.
    """
    def sort_key(pair):
        details = pair[1]
        return (details["first_seen_utc"], parse_date(details["date"], source) or date.min)
    return sorted(seen.items(), key=sort_key, reverse=True)[:count]


def entry_summary(details, source):
    """One line for a feed entry: categories, any extra fields, the site's
    date and the first-seen time. Empty extra fields are left out."""
    categories = ", ".join(details["categories"]) or "none"
    extras = ""
    for field in source.get("extra_fields", []):
        value = details.get(field["key"], "")
        if isinstance(value, list):
            value = ", ".join(value)
        if value:
            extras += f"{field['label']}: {value}. "
    first_seen = details["first_seen_utc"].replace("T", " ").replace("Z", " UTC")
    return (f"Categories: {categories}. {extras}Date on site: {details['date']}. "
            f"First seen by the monitor: {first_seen}.")


def build_feed(seen, source):
    """Build the Atom feed of the page's newest items, as XML text."""
    entries = newest_seen(seen, source["feed_size"], source)

    feed = ET.Element("feed", xmlns="http://www.w3.org/2005/Atom")
    ET.SubElement(feed, "title").text = f"{source['display_name']} ({TOOL_NAME})"
    ET.SubElement(feed, "subtitle").text = source["feed_subtitle"]
    ET.SubElement(feed, "id").text = source["feed_url"]
    ET.SubElement(feed, "link", rel="self", href=source["feed_url"])
    ET.SubElement(feed, "link", rel="alternate", href=source["url"])
    # The newest first-seen time, not the run time, so the file only changes
    # when there is something new. (Before anything is seen, a fixed old date.)
    newest_time = entries[0][1]["first_seen_utc"] if entries else "1970-01-01T00:00:00Z"
    ET.SubElement(feed, "updated").text = newest_time
    author = ET.SubElement(feed, "author")
    ET.SubElement(author, "name").text = TOOL_NAME

    for link, details in entries:
        entry = ET.SubElement(feed, "entry")
        # The clean link is the entry's permanent id, so a changed tracking
        # code can never make the feed reader show an item twice.
        ET.SubElement(entry, "id").text = link
        ET.SubElement(entry, "title").text = details["headline"]
        ET.SubElement(entry, "link", rel="alternate", href=link)
        ET.SubElement(entry, "updated").text = details["first_seen_utc"]
        ET.SubElement(entry, "summary").text = entry_summary(details, source)

    ET.indent(feed)  # one tag per line, so changes are easy to read in Git
    return ('<?xml version="1.0" encoding="utf-8"?>\n'
            + ET.tostring(feed, encoding="unicode") + "\n")


def write_feed(seen, source):
    source["feed_path"].parent.mkdir(parents=True, exist_ok=True)
    source["feed_path"].write_text(build_feed(seen, source), encoding="utf-8", newline="\n")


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


def check_no_redirect(response, source):
    """H2: the page came from exactly the address requested, with no redirect."""
    same_address = response.url == source["url"] and not response.history
    return result("H2", same_address, f"fetched from {response.url}")


def check_item_count(items, source):
    """H3: at least the expected number of items. More is noted but not a failure."""
    count = len(items)
    expected = source["expected_items"]
    if count > expected:
        return result("H3", True, f"{count} items (more than {expected}: noted, not failed)")
    return result("H3", count >= expected, f"{count} items")


def check_items_complete(items, source):
    """H4: every item has a date that parses, a headline and a link."""
    problems = []
    for number, item in enumerate(items, start=1):
        if parse_date(item["date"], source) is None:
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


def check_newest_first(items, source):
    """H7: dates run newest first. Equal dates side by side are fine."""
    dates = [parse_date(item["date"], source) for item in items]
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


def read_snooze_date(source):
    """Return the date H9 is snoozed until, or None if it is not snoozed.

    Lines starting with # are notes. Raises ValueError if the file holds
    anything other than one date like 2027-01-05, so a typo makes H9 fail
    loudly instead of quietly switching it off.
    """
    snooze_path = source["snooze_path"]
    if not snooze_path.exists():
        return None
    # "utf-8-sig" also copes with the invisible marker some Windows editors add.
    lines = snooze_path.read_text(encoding="utf-8-sig").splitlines()
    entries = [line.strip() for line in lines
               if line.strip() and not line.strip().startswith("#")]
    if not entries:
        return None
    if len(entries) > 1:
        raise ValueError(f"expected one date, found {len(entries)} lines")
    return date.fromisoformat(entries[0])


def check_newest_recent(items, today, source):
    """H9: the newest item is at most max_quiet_weekdays weekdays old (set per
    page by Jem), unless she has snoozed this check after confirming a quiet spell."""
    dates = [parse_date(item["date"], source) for item in items]
    dates = [d for d in dates if d is not None]
    if not dates:
        return result("H9", False, "can't check: no item dates parse")
    newest = max(dates)
    age = weekdays_since(newest, today)
    limit = source["max_quiet_weekdays"]
    age_note = (f"newest item ({newest:%d %b %Y}) is {age} weekdays old "
                f"(limit {limit})")

    snooze_name = source["snooze_path"].name
    try:
        snooze_until = read_snooze_date(source)
    except ValueError as problem:
        return result("H9", False, f"can't read {snooze_name}: {problem}")
    if snooze_until is not None and today <= snooze_until:
        return skipped("H9", f"snoozed until {snooze_until:%d %b %Y}; {age_note}")

    if age > limit:
        return result("H9", False,
                      f"{age_note}. This may just be a quiet spell: check "
                      f"{source['url']} by hand, and if so, snooze H9 in "
                      f"data/{source['id']}/{snooze_name}")
    return result("H9", True, age_note)


def check_total_vs_new(total, previous_total, new_count, source):
    """H10: compare the rise in the site's total with the new items found.

    Each page's settings choose one of two rules (both Jem's decisions):

    "at least one new item" (PSC News): if the total went up, at least one
    new item was found. Catches a monitor that has stopped seeing new items
    even though the site says it has published. Rare false alarm: an item
    added with an old date, deep in the archive.

    "every new item found" (Treasury Publications): the total did not rise by
    more than the number of new items found. Also catches items the monitor
    could not see: more new items than fit on the first page, or items
    published with an older date that land below the first page. Expected
    to fail on Budget day and the Budget information release.
    """
    if total is None or previous_total is None:
        return skipped("H10", "no total to compare with the last run")
    rise = total - previous_total
    note = f"total {previous_total} -> {total}, {new_count} new item(s)"
    rule = source["h10_rule"]
    if rule == "at least one new item":
        if rise > 0 and new_count == 0:
            return result("H10", False,
                          f"total rose from {previous_total} to {total} "
                          "but no new items were found")
        return result("H10", True, note)
    if rule == "every new item found":
        if rise > new_count:
            return result("H10", False,
                          f"total rose by {rise} ({previous_total} -> {total}) but "
                          f"only {new_count} new item(s) were found on the first "
                          f"page. Check {source['url']} and the pages after it "
                          "by hand for the rest")
        return result("H10", True, note)
    # A typo in the settings must fail loudly, not switch the check off.
    return result("H10", False, f"unknown h10_rule {rule!r} in the settings")


def run_checks(page, response, previous_total, new_count, today, source):
    """Run every check and return the results in order H1 to H10."""
    if response is None:
        results = [skipped("H1", "no fetch this run (--saved)"),
                   skipped("H2", "no fetch this run (--saved)")]
    else:
        results = [check_status(response), check_no_redirect(response, source)]
    results += [
        check_item_count(page["items"], source),
        check_items_complete(page["items"], source),
        check_pager(page["has_pager"]),
        check_total(page["total"], previous_total),
        check_newest_first(page["items"], source),
        check_clean_links(page["items"]),
        check_newest_recent(page["items"], today, source),
        check_total_vs_new(page["total"], previous_total, new_count, source),
    ]
    return results


# ---------------------------------------------------------------------------
# Printing
# ---------------------------------------------------------------------------

def print_items(items, source):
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
        for field in source.get("extra_fields", []):
            value = item[field["key"]]
            if isinstance(value, list):
                value = ", ".join(value)
            print(f"   {field['label']}: {value or '(none)'}")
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

def run_monitor(source, response, now, write_files):
    """Everything after the fetch: read the page, find new items, check, record.

    Returns the failed checks. With write_files False (the --saved option)
    nothing is written, so trying things out can't alter the record.
    """
    run_time = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    # Always parse the saved file, so what is parsed is exactly what is recorded.
    page = parse_page(source["save_path"].read_bytes(), source)
    print_items(page["items"], source)

    seen = load_seen(source)
    new_items = find_new_items(page["items"], seen)
    print_new_items(new_items)

    results = run_checks(page, response, last_logged_total(source),
                         len(new_items), now.date(), source)
    print_results(results)

    if write_files:
        # Record everything, even when a check failed, so there is evidence.
        write_json(source["items_path"], page["items"])
        add_to_seen(seen, new_items, run_time, source)
        write_json(source["seen_path"], seen)
        write_feed(seen, source)
        append_run(source, run_time, results, page, new_items)

    return [check for check in results if check["status"] == "fail"]


def main():
    arguments = sys.argv[1:]
    saved = "--saved" in arguments
    source_ids = [arg for arg in arguments if not arg.startswith("--")]
    if len(source_ids) != 1:
        sys.exit("Usage: python monitor.py <page ID> [--saved], e.g. python monitor.py psc-news")
    source = load_source(source_ids[0])

    now = utc_now()
    if saved:
        # Re-use the copy from an earlier run; do not contact the site.
        response = None
        write_files = False
        print("Using the saved copy, without fetching or writing anything:", source["save_path"])
    else:
        response = fetch_page(source)
        # Save whatever came back, even an error page, so there is evidence.
        save_page(source, response)
        write_files = True
        print("Requested:   ", source["url"])
        print("Fetched from:", response.url)
        print("HTTP status: ", response.status_code)
        print("Saved", len(response.content), "bytes to", source["save_path"])

    failures = run_monitor(source, response, now, write_files)
    if failures:
        # Ending with an error is what will make the GitHub job fail and email.
        names = "; ".join(f"{check['check']} {check['note']}" for check in failures)
        sys.exit("FAILED: " + names)


if __name__ == "__main__":
    main()
