# Workflow: Job discovery (swarm)

1. **Plan.** From the request derive queries (titles/skills), countries, arrangement, type, size.
   "Find 50 jobs and rank the best 15" → `--target-jobs 50`, later `evaluate --top 15`.
   ```bash
   $J run create --query "React developer" --query "Frontend engineer" \
       --scale standard              # small=5 · standard=12 · large=25 · extensive=50 · max=100 (concurrency targets)
       [--concurrency N] [--sources remotive,remoteok,weworkremotely,arbeitnow] \
       [--agent-sources web_search,company_careers,linkedin,indeed,wellfound,glassdoor] \
       [--companies "Vercel,Supabase"] [--ats greenhouse:vercel:Vercel --ats lever:netflix:Netflix] [--refresh]
   ```
   Tasks already completed in the last 12h are served from cache (no repeated searches) unless `--refresh`.
2. **Adapter workers** (public APIs, parallel threads, rate-limited per host, retried with backoff):
   `$J run adapters --run R` — run in background for big runs.
3. **Agent workers** (sources without public APIs). Loop:
   - `$J run claim --run R --n <batch>` → list of briefs.
   - Dispatch **one sub-agent per brief in a single message** so they run concurrently
     (Claude Code: Agent tool, `subagent_type: general-purpose`; Codex: sub-agents if enabled — see
     `references/agent-orchestration.md`). Prompt = role file contents + the brief JSON.
   - Workers report via `ingest` / `fail`. Expired leases are re-queued automatically.
   - `$J run progress --run R` between batches; tell the user tasks done/failed and jobs found.
4. **Stop early** when the target is clearly met (`run cancel --run R` cancels the rest), or when sources fail —
   say which failed and why.
5. Continue with `workflows/job-evaluation.md`.

For **RESEARCH mode** use `--mode research` and add `--companies`; also dispatch salary-intelligence and
company-research agents for the shortlisted jobs and present a research brief instead of applications.

For **continuous discovery**, schedule a recurring run with the host's scheduler (e.g. Claude Code `/schedule` or
`/loop`) that runs `run create` + `adapters` + `evaluate` and reports only *new* job IDs.
