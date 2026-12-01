# Workflow: Candidate onboarding

1. **Get the resume.** Accept PDF, DOCX, TXT, MD, RTF. `$J profile import <file>`.
   - PDF without `pypdf`/`pdftotext`: read the PDF with your own file tools, save the text, and use
     `$J profile import --text-file resume.txt` (record the original path in the conversation, never modify it).
   - Other formats (images, .pages): extract text with available tools or ask for a PDF/DOCX.
2. **Show the structured profile** (`$J profile show`). Every value carries a badge:
   ✅ verified · 📝 user-provided · 🤖 AI-extracted (needs confirmation) · ❓ inferred (never used as fact).
3. **Corrections.** Apply with `$J profile set --path <path> --value '<json>'`, e.g.
   `--path personal.location --value '"Colombo, Sri Lanka"'`,
   `--path professional.technical_skills --value '["react","next.js"]'` (replaces the list).
4. **Confirm.** When the candidate says it's right: `$J profile confirm --path all` (or per path).
5. **Preferences — only what's missing for the request.** Parse them from the user's words first. Paths:
   `preferences.target_titles`, `target_industries`, `excluded_industries`, `preferred_countries`, `excluded_countries`,
   `excluded_companies`, `work_arrangements` (remote|hybrid|onsite), `employment_types`
   (full_time|part_time|contract|internship|temporary|freelance), `salary` `{minimum, preferred, currency, period}`,
   `working_hours` `{preferred, max_hours_per_week, flexible_required}`, `timezone` ("UTC+5:30"),
   `max_timezone_offset_hours`, `seniority_levels`, `max_required_years`, `relocation`,
   `work_authorization` `{authorized_countries, requires_sponsorship}`, `exclude_keywords`.
6. **Weights / hard filters (optional).** `--path matching.weights --value '{...}'` (must sum to 100);
   toggle filters under `matching.hard_filters`.
7. `$J profile validate` → fix errors; mention warnings.

Never fill gaps by guessing (e.g. country from phone prefix). If you want to suggest a value, say it's a suggestion
and only store it after the candidate agrees.
