# Workflow: Collecting missing candidate information

1. `$J answers resolve --app <id> --questions-file questions.json` (or `answers lookup --question "..."`).
2. For each `missing` item, ask the user **once**, batching related questions; give the expected format
   (e.g. salary: amount + currency + period). Never guess.
3. Store: `$J answers add --question "<exact form question>" --answer '<json>' --type <text|number|date|boolean|choice|multi_choice|salary|work_authorization|relocation|availability> [--options "A|B|C"]`.
   Validation errors → re-ask.
4. Sensitive categories (salary, work authorization, relocation, availability, legal/demographic) are stored
   **unverified**. Read the answer back and on an explicit yes: `$J answers verify --id <answer_id>`.
5. Re-run `answers resolve --app <id>` so the application picks them up.
6. The user can inspect/edit/delete anytime: `answers list`, `answers edit --id --answer`, `answers delete --id`.

Optional demographic/EEO questions: default to "Prefer not to say" only if the user agrees; never infer.
