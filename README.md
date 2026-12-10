# nz-govt-monitor

A small, scheduled monitor that watches New Zealand government web pages and
records what they publish. It currently watches one page: the news page of
the Public Service Commission (https://www.publicservice.govt.nz/news). More
pages will be added, each with its own run, record, feed and alarm.

(This repository was called psc-monitor until 10 Dec 2026.)

## What it does

Once each weekday afternoon (NZ time), a script will:

1. Fetch the PSC News page once, and save a copy of it here.
2. Pick out each news item's date, headline, categories and link, word for word.
3. Note any items it has not seen before, and when it first saw them.
4. Add new items to a news feed that a feed reader can follow.
5. Run a set of health checks, so that a broken monitor shows up as an
   error rather than looking like a quiet week.

## Three separate jobs

- **Record:** this repository's history is a dated, word-for-word record of
  what the page listed and when.
- **Triage:** a feed (`feed/psc-news.xml`) of new items, to read in a feed reader.
- **Alarm:** if any health check fails, the scheduled job fails and GitHub sends
  its standard failed-run email. Alarms never go into the feed.

## Status

Running. GitHub Actions runs the monitor every weekday at 02:17 UTC (3:17pm
NZDT, 2:17pm NZST). The plan, the rules and the build order are in
`CLAUDE.md`.

## Looking after it

- **Weekly:** check the date of the last line in `data/psc-news/runs.csv`. A
  run that never happens can't send an alarm, so this is the only way to
  notice one.
- **If a failure email arrives:** open the run on GitHub's Actions tab, then
  the "Run the monitor" step, and read the health checks. The saved page from
  that run is in the history.
- **If H9 says the newest item is too old:** check the PSC News page by hand.
  If it's just a quiet spell, put a date in `data/psc-news/h9-snooze.txt`
  (instructions inside).

## Files

- `README.md`: this description.
- `CLAUDE.md`: the project brief: what the monitor must do, the rules it
  follows, and the order it is being built in.
- `monitor.py`: the one shared tool. Each run handles one page, named by its
  ID: `python monitor.py psc-news`. It fetches the page once, saves it, picks
  out each item's date, headline, categories and links, works out which items
  are new, runs the health checks (H1 to H10), records the run and rebuilds
  that page's feed. If any check fails, it ends with an error naming each
  failure. Add `--saved` to use the saved copy: nothing is fetched and nothing
  is written.
- `sources/psc-news.json`: the settings for the PSC News page: its address,
  where each part of an item sits on the page (with the evidence for each),
  how many items to expect, how dates are written, the H9 limit and the feed
  size. Each monitored page has one settings file like this.
- `data/psc-news/latest.html`: the most recent copy of the page, exactly as
  received. Git's history keeps every earlier copy.
- `data/psc-news/items.json`: the items picked out on the latest run.
- `data/psc-news/seen.json`: every item the monitor has ever seen, keyed by
  its link, with the time it was first seen (UTC).
- `data/psc-news/runs.csv`: the run log, one line per run: time (UTC), pass or
  fail, item count, total count, new items, and any failed checks.
- `feed/psc-news.xml`: the Atom feed of the newest 50 items, for a feed
  reader. Its public address is
  https://raw.githubusercontent.com/jemima-code/nz-govt-monitor/main/feed/psc-news.xml
- `data/psc-news/h9-snooze.txt`: lets the owner pause health check H9 (newest
  item no more than 18 weekdays old) until a chosen date, after checking by
  hand that the site is just quiet. Instructions are inside the file.
- `.github/workflows/psc-news.yml`: tells GitHub Actions how to run the
  monitor: install Python and the libraries, run the parser test, run the
  monitor, commit the results (signed `github-actions[bot]`), and fail the job
  if any health check failed, which sends GitHub's failure email. It runs every
  weekday at 02:17 UTC, and can be started by hand from the Actions tab.
- `tests/test_parser.py`: a test that runs the parser on a fixed saved copy of
  the page and checks it finds 12 complete items. Run it from the project
  folder with `.venv\Scripts\python -m unittest discover -s tests -v`.
- `tests/fixtures/psc-news-2026-12-09.html`: that fixed copy of the page, from
  9 Dec 2026. It never changes, so a failing test means the code changed.
- `requirements.txt`: the Python libraries the script needs, at exact versions.
- `.gitignore`: tells Git not to track the `.venv` folder, where those
  libraries are installed on this computer, or Python's `__pycache__` folders.

More files will be listed here as they are added.

## How it was made

The code is written with Claude Code, an AI coding assistant, working from the
brief in `CLAUDE.md`. The design decisions are the project owner's.
