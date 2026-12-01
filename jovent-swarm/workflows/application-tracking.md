# Workflow: Application tracking

- Overview: `$J track list` → present a table (company, role, status, follow-up date).
- Detail: `$J track show --app <id>` (documents used, answers used, confirmation evidence, history).
- Updates from the user ("I got an interview with Acme"): `$J track update --app <id> --status interview --note "..." [--follow-up 2026-12-15] [--recruiter '{"name":"...","email":"..."}']`.
- Follow-ups due: `$J track followups` (default follow-up = 7 days after confirmed submission).
- Statuses: discovered · matched · saved · approved · preparing · awaiting_user_input · awaiting_submission_approval ·
  submitted · submission_unconfirmed · interview · assessment · rejected · withdrawn · offer · accepted.
  Invalid transitions are refused. `submitted` can only be set by `submission record` with evidence.
- If the user connected email (e.g. a Gmail connector), you may *search* for confirmation/rejection emails on request
  and propose status updates; apply them only after the user agrees. Never send emails on their behalf without approval.
