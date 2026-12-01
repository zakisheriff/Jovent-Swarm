# Workflow: Job evaluation, presentation and approval

1. `$J evaluate --run R --top 15 [--verify]`
   - De-duplication already happened at ingest (canonical URL, source id, company+title, description similarity);
     merged listings show "+N duplicate listings merged".
   - Fraud heuristics always run. `--verify` also fetches each listing (liveness, expiry, title present).
   - Hard filters are evaluated separately from the weighted score; failures are shown with reasons and ranked
     below eligible jobs. Suspicious/expired jobs rank last.
2. For large or high-stakes runs, dispatch **quality-reviewer** (and optionally **candidate-matching** /
   **job-verification** / **salary-intelligence**) sub-agents on the top results in parallel.
3. **Present** the dashboard (render the markdown; don't dump JSON). Include for each job: position, company, salary,
   location, arrangement, hours, match %, experience, key skills, deadline, source link, verification status,
   reasons, concerns, unknowns. Always keep the disclaimer: match % ≠ probability of being hired.
4. **User actions** (natural language → command):
   - approve 1, 3, 5 → `$J decide approve --job <id> --job <id> ...`
   - reject / not interested → `decide reject` · save for later → `decide save`
   - details → `$J jobs show --job <id>` (summarise; full description on request)
   - change preferences → `profile set ...` then `evaluate` again (no new search needed)
   - more jobs → new run with broader queries/sources or higher scale
5. Approvals are bound to each job's content hash. If a job later changes, the engine voids the approval and you must
   show the change and ask again.
