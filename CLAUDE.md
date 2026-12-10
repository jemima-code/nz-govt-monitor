# nz-govt-monitor (formerly psc-monitor): brief for Claude Code

Jem Traylen, 10 Dec 2026, v0.4. AI-use disclosure: Claude (Opus 5.5) drafted this
brief as an assistant from Jem's orientation doc and her decisions in the 9 Dec
build thread and the 9–10 Dec build sessions; the design decisions are Jem's.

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
Jem knows the basics of Git, GitHub Actions, the command line and this
codebase. Her goal is still to judge whether the code does what it claims,
not to write it. Keep her involvement to the decisions that need her.

Start of every session
- Explain and run `git pull` before changing anything: GitHub Actions commits
  every run, so GitHub is usually ahead of this computer.

Who decides what
- Jem decides: which sources to monitor and when; alarm thresholds (N for H9,
  which checks apply to a site); anything beyond this brief (new tools,
  services, dependencies or features); and anything made public.
- Claude does the groundwork without stopping at each small step, then stops
  once per piece of work with a summary for Jem's decision.
- For a new source, present one decision sheet: what kind of page it is, the
  selectors with evidence from a saved copy, the measured gaps between items
  and a suggested N, which checks apply, and anything odd. Build after Jem
  approves it.
- When there are two reasonable approaches, state the trade-off, recommend
  one, and ask.

Commits and pushes
- One explicit OK from Jem covers committing and pushing one piece of work,
  after she has seen a summary of what changed. Never force-push or rewrite
  history. Never change the Git identity.

Explaining
- Jem uses Claude Code in the desktop app's Code tab on Windows, permission
  mode Manual. Before any command that changes something (files, Git, GitHub,
  a website), say in one plain sentence what it does.
- Define new technical terms the first time they appear. Don't re-explain
  ones Jem already knows (commit, push, pull, workflow, selector, fixture,
  run log, snooze).
- Walk through new files in plain English. For changes to existing files,
  summarise what changed and why.
- Anything Jem must check (output, lists, results) goes in the reply itself:
  she may not see command output.
- When Jem must act herself (PowerShell or a browser), give exact numbered
  steps and what she should see.

Building
- Plain, readable Python: short functions, comments that say why, no
  cleverness. Dependencies: requests and beautifulsoup4 only, versions pinned.
  Python 3.14, locally and in GitHub Actions.
- Never guess a site's structure. Work from a saved copy of the page, with
  evidence for each selector.
- Try changes on pretend runs in a scratch folder before they touch the real
  record. A real run (without --saved) writes to the record: ask before
  doing one on this computer.
- Re-run the failure drill only when the alarm path changes (a new email
  address or forwarding, or changes to how the workflow fails).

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
- Cron: 17 2 * * 1-5 (02:17 UTC, Monday to Friday). That is 3:17pm NZDT, near
  Visualping's weekday checks (3–3:30pm NZ time). After daylight saving ends on
  4 Apr 2027 it becomes 2:17pm NZST; change the hour to 3 to stay near
  Visualping. (Changed from 08:17 UTC on 10 Dec 2026: see "Decisions since v0.2".)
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

## Decisions since v0.2 (10 Dec 2026)
- Schedule: 17 2 * * 1-5 (02:17 UTC, 3:17pm NZDT), near Visualping's checks.
  After daylight saving ends on 4 Apr 2027, change the hour to 3 to stay
  near Visualping. (Replaces the original 08:17 UTC.)
- H9: N = 18 weekdays, chosen after measuring the whole archive. Jem can
  snooze H9 after checking by hand, with a date in data/psc-news/h9-snooze.txt.
- H10 (added): fail if the total count rose but no new item was found.
- --saved: fetches nothing and writes nothing.
- Workflow: parser test first; run commits signed github-actions[bot];
  actions pinned by commit fingerprint.
- Failure email: goes to the GitHub notifications address, which forwards to
  Jem's main inbox. Drill passed 10 Dec 2026.

## Decisions since v0.3 (10 Dec 2026)
- Repository renamed from psc-monitor to nz-govt-monitor: it will hold every
  monitored page (eventually 100+), so its name, the User-Agent and the feed
  addresses must not be PSC-specific.
- Separate runs: each monitored page has its own run, data, feed, run log,
  check settings and failure alarm; a broken page must never stop another
  being checked. Behind them sits one shared copy of the code with a settings
  entry per page. Done 10 Dec 2026: psc_news.py became the shared tool
  monitor.py (run as `python monitor.py <id>`), with settings and selector
  evidence in sources/<id>.json. PSC output was proved identical before and
  after. Where this brief describes PSC's files, they now live there.
- Naming: each page has an ID `site-section`, lowercase, words joined by
  hyphens; site is the organisation's usual short name (psc, treasury, mbie).
  The ID names `data/<id>/`, `feed/<id>.xml` and
  `.github/workflows/<id>.yml`. Display names use full words ("PSC
  Publications"). An ID never changes after the page's first real run.
- Abbreviations in IDs, used consistently; add one only with Jem's approval
  on a decision sheet: pubs = publications.
- Every new source's decision sheet starts with: does it already have an RSS
  or Atom feed? If so, Jem may subscribe directly instead.
- Treasury Publications (treasury-pubs): decision sheet approved by Jem as is,
  10 Dec 2026. Settings and evidence in sources/treasury-pubs.json.
  - Fetch exactly https://www.treasury.govt.nz/publications/search (all
    publication types, newest first by issue date, 32 items a page).
  - robots.txt disallows /publications/search. Jem notified Treasury on
    10 Dec 2026 and chose to proceed: one request per weekday, identified.
  - H9: N = 8 weekdays. H10: "every new item found" (the total may not rise
    by more than the new items found), PSC keeps "at least one new item".
  - Extra fields kept word for word: type (from the link), corporate
    author(s), "Part of". Feed: newest 200 items.
  - Routine monitoring only. Budget day and the Budget information release
    (more than 32 items in a day) will fail H10 as expected; they will get
    a special workflow of their own later.
- Workflows push with up to 5 tries, because two pages' runs may finish at
  the same moment. Each run touches only its own files, so a retry is safe.

## Open items: come back to these
- MBIE (10 Dec 2026): blocked, to resolve later. mbie.govt.nz sits behind
  Imperva Incapsula bot protection: the monitor's requests, and Claude Code's
  own web reader, get a challenge page or an empty page instead of the content.
  Only robots.txt and the top sitemap index came through. We won't try to get
  past the block. Options to choose between: (1) ask MBIE to let the monitor's
  User-Agent through, or to offer an RSS feed; (2) use Jem's working Visualping
  alert for MBIE, first checking whether its emails list titles and links, then
  routing them into Inoreader or this repo. Exact address of the publications
  listing not yet confirmed.

## Out of scope for now
Article text, attachments, PSC Publications, MBIE, other Treasury pages, the
special Budget-day workflow, digests, Google Drive,
any notification channel other than GitHub's failed-run email, and the Code tab's
"Connect GitHub" option.
