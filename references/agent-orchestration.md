# Agent orchestration

## Runtime findings (inspected 2026-12-01)

- **Antigravity**: the native **`swarm` tool** is the required orchestration mechanism. You **must** call `swarm(action="title", ...)` and `swarm(action="add", ...)` (one worker per brief, or `tasks` for sharded slices) rather than `invoke_subagent`. Antigravity's `swarm` tool allows skills that explicitly instruct calling it to start a swarm directly without requiring the user to type `/swarm`.
- **Claude Code** (and **Codex**): `/swarm` does not exist as a built-in, skill, or plugin in Claude Code or Codex, so Jovent Swarm does not depend on it there.
- **Claude Code**: the **Agent tool** spawns sub-agents. Several Agent calls in one assistant
  message run concurrently; each returns a final report. Sub-agents inherit shell + web tools, so they can call
  `jovent.py ingest/fail` themselves. Use `subagent_type: "general-purpose"` and optionally `model: "haiku"`/`"sonnet"`
  for cheap discovery/verification workers.
- **Codex**: skills live in `~/.codex/skills/<name>/SKILL.md` (UI metadata in `agents/openai.yaml`). If the Codex build
  exposes sub-agent spawning (multi-agent feature), dispatch briefs the same way; otherwise execute briefs sequentially
  and say so. Adapter tasks are always parallel (thread pool inside `jovent.py`) regardless of runtime.

## Two worker types, one task board

| | Adapter workers | Agent workers |
|---|---|---|
| Runs where | inside `jovent.py run adapters` (ThreadPoolExecutor) | host sub-agents |
| For | public no-auth APIs: Remotive, RemoteOK, We Work Remotely, Arbeitnow, Greenhouse/Lever/Ashby boards | web search, company career pages, LinkedIn/Indeed/Glassdoor/Wellfound public pages, research, writing, review |
| Cost | ~free, deterministic | LLM tokens |
| Parallelism | `run.concurrency` threads, per-host rate limit (1 req/s) | one sub-agent per claimed brief |

State lives in `$JOVENT_HOME/runs/<run_id>.json` (file-locked). Tasks: `pending → running (lease) → done | failed | cancelled`.
- **Lease/timeout:** adapter 60s, agent 900s. Expired leases are reclaimed on the next claim → retry.
- **Retries:** up to 3 attempts; non-retryable errors (login wall, 4xx) fail immediately (`fail --no-retry`).
- **Duplicate work:** tasks carry a `dedupe_key`; identical tasks in a run are planned once; completed keys are cached
  12h across runs.
- **Idempotent ingest:** results for a task that is already `done` are refused.
- **Shared DB:** all workers write into the structured job DB (`jobs/`), which de-duplicates on insert. Agents never
  exchange free-text messages with each other.

## Sizing

| Scale | Concurrency target | Typical use |
|---|---|---|
| small | 5 | ≤15 jobs wanted, one role |
| standard | 12 | 15–60 jobs, a few queries |
| large | 25 | 60–150 jobs, several countries/categories |
| extensive | 50 | research sweeps |
| max | 100 | only when there really are ≥100 independent tasks and the host/rate limits allow it |

Concurrency = min(scale target, number of independent pending tasks). Never spawn agents for their own sake:
cover a source with an adapter when one exists, batch agent claims (`--n`) to the host's practical parallel limit
(Claude Code: ~5–10 sub-agents per message is a sensible batch), and stop when the target number of good jobs is met.

## Spec role → implementation map

| Spec role | Implemented by |
|---|---|
| 1 Job Discovery | adapter tasks + `agents/job-discovery.md` |
| 2 Company Research | `agents/company-research.md` |
| 3 Technical Matching, 5 Working Conditions, 7 Experience Matching | `matching.py` (deterministic) + `agents/candidate-matching.md` (nuance) |
| 4 Salary Intelligence | `salary.py` + `agents/salary-intelligence.md` |
| 6 Job Verification | `verification.py` + `agents/job-verification.md` |
| 8 Duplicate Detection | `jobs.deduplicate` / `JobDB.upsert` (deterministic, at ingest) |
| 9 Opportunity Ranking | `matching.rank` |
| 10 Quality Reviewer | `agents/quality-reviewer.md` + `review` / `doc check` |
| Application swarm | `resume-tailoring`, `cover-letter`, `application-assistant`, `quality-reviewer` |

## Briefs

`run claim` returns per task: ids, role, mode, objective, source, params, `role_instructions` (file path),
`candidate_context` (least-privilege view for the role), `output_schema`, `tool_permissions`, `forbidden`, `limits`
(max results, timeout, lease expiry), `report` (exact success/failure commands), and the untrusted-content warning.
Dispatch prompt template:

```
You are a Jovent Swarm worker. Follow these role instructions:
<contents of role_instructions>
Your task brief (JSON):
<brief>
Write results to a temp JSON file and run the brief's report command. End with one summary line.
```

## Monitoring

`run progress` → counts by state and kind, jobs found, failures. Report progress to the user between batches. Token
and API use: prefer adapters, cache hits, smaller worker models; note the number of sub-agents spawned in the summary.
