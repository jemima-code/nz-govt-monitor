# nz-govt-monitor

A small, scheduled monitor that watches New Zealand government web pages and
records what they publish. Each page has its own run, record, feed and alarm.

(This repository was called psc-monitor until 10 Dec 2026.)

## Pages watched

| ID | Page | Feed |
|---|---|---|
| `psc-news` | PSC News: https://www.publicservice.govt.nz/news | https://raw.githubusercontent.com/jemima-code/nz-govt-monitor/main/feed/psc-news.xml |
| `treasury-pubs` | Treasury Publications (publication search, all types): https://www.treasury.govt.nz/publications/search | https://raw.githubusercontent.com/jemima-code/nz-govt-monitor/main/feed/treasury-pubs.xml |

## What it does

Once each weekday afternoon (NZ time), for each page, a script will:

1. Fetch the page once, and save a copy of it here.
2. Pick out each item's date, headline, categories and link (and, for some
   pages, extra details such as the author), word for word.
3. Note any items it has not seen before, and when it first saw them.
4. Add new items to that page's feed, which a feed reader can follow.
5. Run a set of health checks, so that a broken monitor shows up as an
   error rather than looking like a quiet week.

## Three separate jobs

- **Record:** this repository's history is a dated, word-for-word record of
  what each page listed and when.
- **Triage:** one feed per page (`feed/<ID>.xml`) of new items, to read in a
  feed reader.
- **Alarm:** if any health check fails, that page's scheduled job fails and
  GitHub sends its standard failed-run email. Alarms never go into the feeds.

## Status

Running. GitHub Actions runs each page every weekday at 02:17 UTC (3:17pm
NZDT, 2:17pm NZST). The plan, the rules and the build order are in
`CLAUDE.md`.

## Looking after it

- **Weekly:** check the date of the last line in each page's
  `data/<ID>/runs.csv`. A run that never happens can't send an alarm, so this
  is the only way to notice one.
- **If a failure email arrives:** it names the page's workflow. Open the run
  on GitHub's Actions tab, then the "Run the monitor" step, and read the
  health checks. The saved page from that run is in the history.
- **If H9 says the newest item is too old:** check that page by hand. If it's
  just a quiet spell, put a date in `data/<ID>/h9-snooze.txt` (instructions
  inside). Treasury publishes nothing from just before Christmas to mid
  January, so expect to snooze it then.
- **If H10 fails for Treasury Publications:** the total rose by more than the
  new items found, so some new items are on page 2 or later. Check the
  publication search by hand. This is expected on Budget day and on the day
  of the Budget information release.

## Files

- `README.md`: this description.
- `CLAUDE.md`: the project brief: what the monitor must do, the rules it
  follows, the decisions made, and the order it was built in.
- `monitor.py`: the one shared tool. Each run handles one page, named by its
  ID: `python monitor.py psc-news`. It fetches the page once, saves it, picks
  out each item's details, works out which items are new, runs the health
  checks (H1 to H10), records the run and rebuilds that page's feed. If any
  check fails, it ends with an error naming each failure. Add `--saved` to use
  the saved copy: nothing is fetched and nothing is written.
- `sources/<ID>.json`: one settings file per page: its address, where each
  part of an item sits on the page (with the evidence for each), how many
  items to expect, how dates are written, the H9 limit, which H10 rule
  applies, the feed size, and any extra fields to keep.
- `data/<ID>/latest.html`: the most recent copy of the page, exactly as
  received. Git's history keeps every earlier copy.
- `data/<ID>/items.json`: the items picked out on the latest run.
- `data/<ID>/seen.json`: every item the monitor has ever seen on that page,
  keyed by its link, with the time it was first seen (UTC).
- `data/<ID>/runs.csv`: the run log, one line per run: time (UTC), pass or
  fail, item count, total count, new items, and any failed checks.
- `data/<ID>/h9-snooze.txt`: lets the owner pause health check H9 (newest
  item no more than N weekdays old: 18 for PSC News, 8 for Treasury
  Publications) until a chosen date, after checking by hand that the site is
  just quiet. Instructions are inside the file.
- `feed/<ID>.xml`: the Atom feed of the page's newest items (50 for PSC News,
  200 for Treasury Publications), for a feed reader.
- `.github/workflows/<ID>.yml`: one per page. Tells GitHub Actions how to run
  the monitor for that page: install Python and the libraries, run the parser
  tests, run the monitor, commit the results (signed `github-actions[bot]`,
  trying the push up to 5 times in case another page's run pushed at the
  same moment), and fail the job if any health check failed, which sends
  GitHub's failure email. Each runs every weekday at 02:17 UTC, and can be
  started by hand from the Actions tab.
- `tests/test_parser.py`: tests that run each page's parser on a fixed saved
  copy of that page and check it finds complete items (12 for PSC News, 32
  for Treasury Publications). Run them from the project folder with
  `.venv\Scripts\python -m unittest discover -s tests -v`.
- `tests/fixtures/`: those fixed copies: `psc-news-2026-12-09.html` and
  `treasury-pubs-2026-12-10.html`. They never change, so a failing test means
  the code or settings changed.
- `requirements.txt`: the Python libraries the script needs, at exact versions.
- `.gitignore`: tells Git not to track the `.venv` folder, where those
  libraries are installed on this computer, or Python's `__pycache__` folders.

## How it was made

The code is written with Claude Code, an AI coding assistant, working from the
brief in `CLAUDE.md`. The design decisions are the project owner's.
