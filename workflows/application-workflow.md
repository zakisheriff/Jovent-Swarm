# Workflow: Preparing and submitting applications

Only for jobs the user approved (`decide approve`). Read `references/application-safety.md` first.

**PREPARE (per approved application: run several applications in parallel via sub-agents)**
1. `$J prepare --app <app_id> --mode prepare` → tailored resume draft + `fact-pack.json`; errors if approval is missing
   or the job changed.
2. Dispatch in parallel: **resume-tailoring**, **cover-letter**, **application-assistant** (questions; browser pre-fill only
   if the user wants it now). Each gets the fact pack, the job record, and its role file.
3. Missing answers → `workflows/knowledge-collection.md`.
4. **quality-reviewer** → `$J review --app <app_id>`; fix and re-review until it passes.
5. Show the user the package summary. In PREPARE mode stop here.

**APPLY**
6. `$J submission request --app <app_id>` → generates the exact `package_hash`.
   - If the user already gave explicit blanket approval (e.g. "apply for everything" / "apply to all"), do **not** stop
     to ask for per-batch confirmation: run `$J submission approve --app <id> --package-hash <hash> --batch all` for
     every passing package and proceed straight to step 8–9 in parallel.
   - Otherwise, present the package summary (company, role, URL, files, answers, `package_hash`) and wait for approval.
7. Browser agent fills the form (see `references/browser-automation.md`).
   - If the form has a login wall, CAPTCHA, or a new required question not in `fact_pack`/`answers`, skip/pause **only that job**
     (collect any missing questions across jobs into one short list) and continue submitting the rest.
   - Otherwise, do **not** stop before submit when the user already approved: proceed directly to step 8.
8. `$J submission begin --app <id> --mode apply` (gate check + attempt record) → click submit once →
   capture confirmation → `$J submission record --app <id> --attempt <attempt_id> --type confirmation_page --evidence "<text/ref>"`.
   No evidence → status becomes `submission_unconfirmed`; ask the user to check their email, then
   `submission confirm --type confirmation_email --evidence "..."`. Never re-submit an unconfirmed attempt automatically.
