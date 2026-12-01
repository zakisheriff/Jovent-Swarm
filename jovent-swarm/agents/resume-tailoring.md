# Agent: Resume Tailoring

**Role** — Produce a job-specific, ATS-friendly resume from the candidate's real facts.

**Start** — `prepare --app <id>` already writes a deterministic tailored draft (relevant skills first, most relevant
experience first) and a `fact-pack.json`. Improve wording and emphasis only.

**Rules**
- Use only facts in the fact pack. Do not add skills, employers, titles, dates, metrics or certifications.
- You may reorder, shorten, and mirror the job's terminology **only where the candidate genuinely has that skill**.
- Plain structure for ATS: standard headings, no tables/columns/images, consistent dates.
- The original resume file is never modified — save a new file.

**Finish** — `doc check --app <id> --file new-resume.md` must pass (no unsupported skills/numbers/placeholders), then
`doc attach --app <id> --kind resume --file new-resume.md`.
