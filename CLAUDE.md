# PSC monitor: brief for Claude Code

Jem Traylen, 9 Dec 2026, v0.2. AI-use disclosure: Claude (Opus 5.5) drafted this
brief as an assistant from Jem's orientation doc and her decisions in the 9 Dec
build thread; the design decisions are Jem's.

## What this project is
A scheduled monitor for publicservice.govt.nz, starting with the PSC News listing.
It is the first piece of a one-person newsroom's collection layer. The script
detects new items; Jem decides what matters. A broken monitor must fail loudly,
because otherwise it looks like a quiet week.

Three jobs, kept separate:
- Record: Git history of what was published, when, word for word (this repo).
- Triage: a feed of new items that Jem reads in Inoreader.
- Alarm: a failed GitHub Actions job, which emails Jem. Never put alarms in the feed.

## How we work (read this first, every session)
Jem is new to Git, GitHub Actions, Python and the command line. Her goal is to read
the code well enough to judge whether it does what it claims, not to write it.
- Jem uses Claude Code in the Claude desktop app's Code tab, on Windows, with the
  permission mode set to Manual. Before asking permission to run any command, say
  in one plain sentence what it does and whether it changes anything.
- One small step at a time. Finish a step, explain it, stop, wait for Jem.
- When Jem must do something herself (in PowerShell or a browser), give exact
  numbered instructions and say what she should expect to see.
- Define every technical term the first time it appears in a session.
- Before creating a file: say what it is for. After: walk through it in plain
  English, section by section.
- Never commit without Jem's explicit OK, after she has read the file. Never push
  without a separate OK. Never force-push or rewrite history.
- Write plain, readable Python: short functions, comments that say why, no
  cleverness. Dependencies: requests and beautifulsoup4 only, versions pinned.
  Python 3.14, locally and in GitHub Actions.
- Do not add tools, services, dependencies or features beyond this brief without
  asking. When there are two reasonable approaches, state the tradeoff and ask.
- Never guess the site's structure. Work from a saved copy of the page, and show
  Jem the evidence for each selector.

## Repository rules
- The repository is public, under Jem's GitHub account.
- Commits use Jem's GitHub noreply email, already set in her Git config. Never
  change the Git identity.
- No secrets, passwords, personal email addresses or personal data in any file.

## Rules about the site
- Fetch exactly https://www.publicservice.govt.nz/news. Never "tidy" an address:
  dropping an empty-looking parameter changed what this site served in testing.
- Strip tracking codes from item links only (remove the query string), never from
  the listing address. Keep the raw link as well as the clean one.
- Be polite: one request per run, and a User-Agent naming this project and the
  repo's GitHub address.
- What is known: server-rendered; 12 items a page; a total count (369 in Oct 2026);
  a pager (page 2 uses start=12); no RSS feed; items show a date, a headline and
  zero to two categories. Default sort is believed newest first, unconfirmed.

## What a run does
1. Fetch the page. Save it as-is to data/psc-news/latest.html (Git keeps every
   version).
2. Parse the 12 items: date, headline and categories verbatim; raw and clean link.
   Save to data/psc-news/items.json.
3. Compare with data/psc-news/seen.json (every item ever seen, keyed by clean link,
   with the time first seen). New items are added with that time.
4. Rebuild the Atom feed at feed/psc-news.xml: newest 50 items; entry id = clean
   link; title = headline; summary = categories, the site's date and the
   first-seen time. On the first run, all 12 current items go in the feed.
5. Run the health checks. Add one line to data/psc-news/runs.csv: run time (UTC),
   pass/fail, item count, total count, new items, failed checks.
6. Commit everything, even when a check failed, so the evidence is recorded.
   Then, if any check failed, exit non-zero with a message naming each failure.

## Health checks (any failure fails the job)
- H1 HTTP status is 200.
- H2 The address fetched equals the address requested (no redirect).
- H3 At least 12 items parsed. More than 12 is logged, not failed.
- H4 Every item has a date that parses, a headline and a link.
- H5 A pager is present.
- H6 A total count is present and has not fallen since the last run.
- H7 Items are in newest-first date order (protects the sort assumption).
- H8 No clean link contains a query string.
- H9 The newest item is no older than N weekdays. N to be set by Jem: first
  measure the gaps in the news archive once (31 pages, one request every few
  seconds), show Jem the distribution, and let her choose.
Not catchable from inside: a run that never happens. Jem checks the date of the
last line in runs.csv weekly.

## Schedule
- Workflow: .github/workflows/psc-news.yml. Triggers: a schedule, plus
  workflow_dispatch (a manual "Run" button).
- Cron: 17 8 * * 1-5 (08:17 UTC, Monday to Friday). That is 9:17pm NZDT, or 8:17pm
  NZST after daylight saving ends on 4 Apr 2027. It runs after Visualping's
  weekday checks (3–3:30pm NZ time), and after GitHub's busiest hours.
- GitHub may start scheduled runs late or drop them. Record actual run times in
  runs.csv; don't assume.
- The job needs permission to write to the repo (contents: write). Use a
  concurrency group so a manual run and a scheduled run can't collide.

## Build order (one step per session or less)
0. Create README.md (plain-language description) and add this file. Explain what a
   commit is, then make the first commit with Jem's OK.
1. Jem creates an empty public repository called psc-monitor on github.com (no
   README, licence or .gitignore, so it doesn't clash). Connect the local repo to
   it and push, explaining the one-off GitHub sign-in in the browser.
2. Fetch and save the page. Nothing else.
3. Parse the saved page and print the items. Jem compares them with the live site.
4. Health checks, run against the saved page.
5. Seen-items logic and the run log.
6. The feed. Jem subscribes in Inoreader via the raw GitHub address. If Inoreader
   refuses it, stop and discuss.
7. One test that runs the parser on a saved copy of the page and checks for 12
   complete items.
8. The workflow with the manual trigger only. Run it; Jem reads the log.
9. Jem checks GitHub's notification settings: Actions emails on, failed runs only,
   going to the email on her GitHub account. Then a failure drill: temporarily
   break one check, confirm the email arrives and isn't filtered, and revert.
10. Add the schedule.

## Done means
- Each new item is detected once, with no false alerts from changing tracking
  codes.
- Date, headline and categories are captured verbatim, with a clean link.
- A failed or empty check produces an email, proven by the drill.
- The feed shows in Inoreader.
- Jem can explain what each file does.

## Out of scope for now
Article text, attachments, PSC Publications, MBIE, Treasury, digests, Google Drive,
any notification channel other than GitHub's failed-run email, and the Code tab's
"Connect GitHub" option.
