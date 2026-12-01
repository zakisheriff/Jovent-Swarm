# Matching algorithm

Implemented in `scripts/jovent/matching.py`. Output per job: `overall`, `components`, `passes_hard_filters`,
`hard_filter_failures`, `matched_skills`, `missing_skills`, `reasons_match`, `concerns`, `unknowns`, disclaimer.

## Weighted score (defaults, customisable — must sum to 100)

| Component | Weight | Computation (0–1) |
|---|---|---|
| skills | 30 | 0.8 × required matched share + 0.2 × preferred matched share |
| experience | 20 | 1 if years ≥ required min (0.75 if > max+3, over-qualified); else 1 − gap/min |
| responsibilities | 15 | 0.6 × best title similarity to target titles + 0.4 × overlap of all job skills |
| salary | 15 | job max (normalised to candidate currency/period) ≥ preferred → 1; ≥ minimum → 0.7–1; below → ≤0.5 |
| hours_timezone | 10 | UTC offset diff ≤ allowed (default 4h) → 1, decays over 8h; +0.3 if flexible required & offered |
| location | 5 | arrangement accepted → 1 else 0.1; blended with preferred country for non-remote |
| education | 5 | candidate degree level ≥ required → 1; lower → 0.4 |

Unknown data → 0.5 (neutral) **and** listed in `unknowns` — never imputed.
Change weights: `profile set --path matching.weights --value '{"skills":40,"experience":20,"responsibilities":10,"salary":15,"hours_timezone":5,"location":5,"education":5}'`.

## Hard filters (independent of the score)

min_salary (10% tolerance only when FX conversion is approximate) · work_arrangement · employment_type ·
excluded_countries · excluded_companies · excluded_industries · max_required_years · work_authorization
("<country> only" restrictions, "no sponsorship" when sponsorship is required) · exclude_keywords.
Unknown job data does not fail a filter; it is shown as unknown. Failing jobs are ranked after eligible ones and the
failure reason is displayed — a high score never hides it.

## Salary normalisation
`salary.py` parses strings like "$3,000–$4,000 per month", "£40k-£50k a year", "USD 25/hr", "40-50k EUR".
Periods annualised (hour×2080, day×260, week×52, month×12). Currency via an approximate static FX table (override
with `JOVENT_FX_FILE`). Unknown currency/period → `uncertain: true`, not compared.

**Match % is fit, not hiring probability.**
