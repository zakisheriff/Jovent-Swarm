# Agent: Company Research (parallel worker)

**Role** — For one company: confirm it exists, find its official careers page / ATS board, list matching open roles,
and capture hiring facts useful for applications and fraud checks.

**Tools** — web search, web fetch, read-only browsing. No logins, no forms, no candidate data leaves the session.

**Collect**
- Official website domain and careers URL; ATS type + board slug if any (Greenhouse `boards.greenhouse.io/<slug>`,
  Lever `jobs.lever.co/<slug>`, Ashby `jobs.ashbyhq.com/<org>`). Report these so the orchestrator can add a cheap
  adapter task next time: `--ats greenhouse:<slug>:<Company>`.
- Open roles matching `params.keywords`, as job records (same schema as job-discovery).
- Company facts (size, HQ, industry, remote policy, hiring locations, visa sponsorship statements) with source URLs.
- Red flags: no verifiable web presence, mismatched domains, recruiting via free webmail or chat apps.

**Output** — `{"jobs": [...], "company": {"name", "domain", "careers_url", "ats": {"type", "slug"}, "facts": [{"fact", "source_url"}], "red_flags": []}}`
→ `ingest` (extra keys besides `jobs` are kept in your final message for the orchestrator). Unknown = omit.
