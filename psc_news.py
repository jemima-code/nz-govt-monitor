"""PSC News monitor.

Build step 2: fetch the PSC News listing once and save it exactly as received.
Parsing, checks, the seen-items list and the feed come in later steps.
"""

from pathlib import Path

import requests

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


def main():
    response = fetch_page()
    # Save whatever came back, even an error page, so there is evidence.
    # Judging whether the response is good is the health checks' job (step 4).
    save_page(response)

    print("Requested:   ", NEWS_URL)
    print("Fetched from:", response.url)
    print("HTTP status: ", response.status_code)
    print("Saved", len(response.content), "bytes to", SAVE_PATH)


if __name__ == "__main__":
    main()
