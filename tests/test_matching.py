from helpers import TempStoreCase, job
from jovent.matching import DISCLAIMER, hard_filters, parse_utc_offset, rank, score_job


class Scoring(TempStoreCase):
    def test_good_match_scores_high_with_explanations(self):
        prof = self.make_profile()
        s = score_job(prof, job())
        self.assertTrue(s["passes_hard_filters"])
        self.assertGreater(s["overall"], 70)
        self.assertEqual(s["missing_skills"], [])
        self.assertTrue(any("required skills" in r for r in s["reasons_match"]))
        self.assertEqual(s["disclaimer"], DISCLAIMER)
        self.assertEqual(set(s["components"]), {"skills", "experience", "responsibilities", "salary",
                                                "hours_timezone", "location", "education"})

    def test_missing_skills_reported(self):
        s = score_job(self.make_profile(), job(description="Remote. 2+ years experience with Kotlin and Swift."))
        self.assertEqual(set(s["missing_skills"]), {"kotlin", "swift"})
        self.assertLess(s["components"]["skills"], 1)

    def test_unknowns_are_neutral_not_guessed(self):
        s = score_job(self.make_profile(), job(salary=None, timezone=None, description="Remote role. React."))
        self.assertEqual(s["components"]["salary"], 50.0)
        self.assertIn("salary", s["unknowns"])
        self.assertIn("Salary not disclosed", s["concerns"])

    def test_custom_weights(self):
        prof = self.make_profile()
        w = {"skills": 100, "experience": 0, "responsibilities": 0, "salary": 0, "hours_timezone": 0, "location": 0, "education": 0}
        self.assertEqual(score_job(prof, job(), w)["overall"], 100.0)
        with self.assertRaises(ValueError):
            score_job(prof, job(), {**w, "skills": 90})

    def test_timezone_parsing(self):
        self.assertEqual(parse_utc_offset("UTC+5:30"), 5.5)
        self.assertEqual(parse_utc_offset("GMT-5"), -5)
        self.assertEqual(parse_utc_offset("9am-5pm EST"), -5)
        self.assertIsNone(parse_utc_offset("whenever"))


class HardFilters(TempStoreCase):
    def test_salary_below_minimum_fails_even_with_high_score(self):
        prof = self.make_profile()
        s = score_job(prof, job(salary="$800 - $1,200 per month"))
        self.assertFalse(s["passes_hard_filters"])
        self.assertEqual(s["hard_filter_failures"][0]["filter"], "min_salary")

    def test_salary_cross_currency_and_period(self):
        prof = self.make_profile()
        self.assertEqual(hard_filters(prof, job(salary="£30k-£36k a year"))[0], [])  # ~3,175 USD/month
        fails, _ = hard_filters(prof, job(salary="LKR 150,000 per month"))  # ~495 USD
        self.assertEqual(fails[0]["filter"], "min_salary")

    def test_unknown_salary_does_not_fail(self):
        fails, unknown = hard_filters(self.make_profile(), job(salary=None))
        self.assertEqual(fails, [])
        self.assertTrue(any("salary" in u for u in unknown))

    def test_arrangement_type_country_keyword_company(self):
        prof = self.make_profile(excluded_countries=["Germany"], exclude_keywords=["crypto"], excluded_companies=["Evil Corp"])
        cases = [
            (job(work_arrangement="onsite"), "work_arrangement"),
            (job(employment_type="contract"), "employment_type"),
            (job(location="Berlin, Germany"), "excluded_countries"),
            (job(description="Remote full-time crypto exchange. React."), "exclude_keywords"),
            (job(company="Evil Corp"), "excluded_companies"),
        ]
        for j, name in cases:
            fails, _ = hard_filters(prof, j)
            self.assertIn(name, [f["filter"] for f in fails], name)

    def test_experience_and_authorization(self):
        prof = self.make_profile(max_required_years=3,
                                 work_authorization={"authorized_countries": ["Sri Lanka"], "requires_sponsorship": True})
        fails = [f["filter"] for f in hard_filters(prof, job(description="Remote. 7+ years of experience. React."))[0]]
        self.assertIn("max_required_years", fails)
        fails = [f["filter"] for f in hard_filters(prof, job(location="USA only"))[0]]
        self.assertIn("work_authorization", fails)
        fails = [f["filter"] for f in hard_filters(prof, job(description="Remote. We do not sponsor visas. React."))[0]]
        self.assertIn("work_authorization", fails)

    def test_disabled_filter_is_ignored(self):
        prof = self.make_profile()
        prof["matching"]["hard_filters"]["min_salary"] = False
        self.assertEqual(hard_filters(prof, job(salary="$100 per month"))[0], [])

    def test_rank_puts_failures_and_suspicious_last(self):
        prof = self.make_profile()
        good = job()
        bad = job(title="Frontend Developer II", url="https://x.com/2", company="Low Pay", salary="$500 per month")
        sus = job(title="Frontend Dev", url="https://y.com/3", company="Scam")
        sus["verification"] = {"status": "suspicious", "checks": [], "flags": []}
        order = [r["job_id"] for r in rank(prof, [sus, bad, good])]
        self.assertEqual(order, [good["job_id"], bad["job_id"], sus["job_id"]])
        self.assertEqual(len(rank(prof, [sus, bad, good], include_failed=False)), 1)
