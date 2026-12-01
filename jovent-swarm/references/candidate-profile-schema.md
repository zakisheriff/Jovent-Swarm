# Candidate profile schema

Template: `templates/candidate-profile.json`. Stored at `$JOVENT_HOME/profiles/<candidate_id>.json`.

**Field wrapper** (every personal/professional value): `{"value", "provenance", "confidence", "updated_at"}`.

| provenance | meaning | usable in matching | usable in documents/answers |
|---|---|---|---|
| verified | confirmed by candidate | yes | yes |
| user_provided | typed by candidate | yes | yes |
| ai_extracted | parsed from resume | yes (flagged) | only with explicit `--include-unconfirmed` after the user agrees; better: confirm first |
| inferred | guessed | no | **never** |

Sections: `personal` (full_name, email, phone, country, location, linkedin, github, portfolio, website),
`professional` (summary, years_experience, experience[], internships[], education[], projects[], technical_skills[],
soft_skills[], certifications[], achievements[], languages[]), `preferences` (raw values stated by the candidate —
see `workflows/candidate-onboarding.md` for all keys), `matching` (`weights`, `hard_filters` toggles),
`source_documents` (original resume path — never modified).

**Least-privilege views** (`profile view --role <role>`): discovery workers get skills/titles/preferences only — no
name, email or phone; cover-letter gets name + professional facts; only the application assistant sees contact
details. Inferred values are excluded from every view.

Answer bank: `templates/application-answer-bank.json`; jobs: `templates/job-record.json`; applications:
`templates/application-record.json`.
