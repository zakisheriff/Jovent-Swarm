# Job source strategy

Priority: official company career pages / ATS boards → reputable remote boards with public APIs → aggregators via
public pages → search-engine-indexed listings.

| Source | Access | How Jovent uses it |
|---|---|---|
| Greenhouse boards (`boards-api.greenhouse.io/v1/boards/<slug>/jobs`) | public JSON | adapter `--ats greenhouse:<slug>:<Name>` |
| Lever (`api.lever.co/v0/postings/<slug>`) | public JSON | adapter `--ats lever:<slug>:<Name>` |
| Ashby (`api.ashbyhq.com/posting-api/job-board/<org>`) | public JSON | adapter `--ats ashby:<org>:<Name>` |
| Remotive (`remotive.com/api/remote-jobs`) | public JSON (free tier returns a limited recent sample) | adapter `remotive` |
| RemoteOK (`remoteok.com/api`) | public JSON; terms require linking back to RemoteOK | adapter `remoteok` (URL kept) |
| We Work Remotely (RSS) | public RSS | adapter `weworkremotely` |
| Arbeitnow (`arbeitnow.com/api/job-board-api`) | public JSON (EU-heavy) | adapter `arbeitnow` |
| Company career pages | public web | agent `company_careers` |
| LinkedIn Jobs | login/anti-bot heavy; ToS restricts automation | agent `linkedin`: public guest pages only; stop at walls |
| Indeed | anti-bot; no public API | agent `indeed` via web search results; no scraping around protections |
| Glassdoor | mostly login-gated | agent `glassdoor`: public info only |
| Wellfound | login for applying | agent `wellfound`: public listings only |
| Search engines | host web-search tool | agent `web_search`: `site:boards.greenhouse.io`, `site:jobs.lever.co`, `site:jobs.ashbyhq.com`, `site:apply.workable.com` |

Rules: send only search terms to sources (never candidate data); respect rate limits (1 req/s/host built in);
never bypass CAPTCHAs, logins, paywalls or bot protection — record the block and offer the user a manual handoff
("open this search in your browser and paste the listings you like"). Employer-provided feeds/APIs can be added as
new adapters in `scripts/jovent/sources.py` (`ADAPTERS` dict).
