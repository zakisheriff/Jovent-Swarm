# Workflow: Preparing and submitting applications

Only for jobs the user approved (`decide approve`). Read `references/application-safety.md` first.

**PREPARE (per approved application — run several applications in parallel via sub-agents)**
1. `$J prepare --app <app_id> --mode prepare` → tailored resume draft + `fact-pack.json`; errors if approval is missing
   or the job changed.
2. Dispatch in parallel: **resume-tailoring**, **cover-letter**, **application-assistant** (questions; browser pre-fill only
   if the user wants it now). Each gets the fact pack, the job record, and its role file.
3. Missing answers → `workflows/knowledge-collection.md`.
4. **quality-reviewer** → `$J review --app <app_id>`; fix and re-review until it passes.
5. Show the user the package summary. In PREPARE mode stop here.

**APPLY**
6. `$J submission request --app <app_id>` → present the exact package (company, role, URL, resume + cover letter file
   paths, every answer, highlighted sensitive answers) and its `package_hash`.
7. Only on explicit approval of *this* package (or an explicitly listed batch):
   `$J submission approve --app <id> --package-hash <hash> [--batch <name>]`.
8. Browser agent fills the form (see `references/browser-automation.md`), stops before submit, and reports.
   If anything in the form differs from the approved package (new required question, different upload), go back to step 3.
9. `$J submission begin --app <id> --mode apply` (gate check + attempt record) → click submit once →
   capture confirmation → `$J submission record --app <id> --attempt <attempt_id> --type confirmation_page --evidence "<text/ref>"`.
   No evidence → status becomes `submission_unconfirmed`; ask the user to check their email, then
   `submission confirm --type confirmation_email --evidence "..."`. Never re-submit an unconfirmed attempt automatically.
