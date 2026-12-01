import unittest

from helpers import job
from jovent.jobs import canonical_url, deduplicate, is_duplicate, JobDB
from jovent.salary import normalise, parse_salary
from jovent.storage import Store
import tempfile


class JobParsing(unittest.TestCase):
    def test_fields_extracted_from_description(self):
        j = job()
        self.assertEqual(j["work_arrangement"], "remote")
        self.assertEqual(j["employment_type"], "full_time")
        self.assertEqual(j["experience_years_min"], 2)
        self.assertEqual(set(j["required_skills"]), {"react", "typescript", "next.js"})
        self.assertEqual(j["preferred_skills"], ["docker"])
        self.assertEqual((j["salary"]["min"], j["salary"]["max"], j["salary"]["currency"], j["salary"]["period"]),
                         (3000, 4000, "USD", "month"))
        self.assertIn("required_skills", j["derived_fields"])

    def test_missing_fields_are_null_not_invented(self):
        j = job(description="We build things.", salary=None, timezone=None)
        self.assertIsNone(j["salary"])
        self.assertIsNone(j["experience_years_min"])
        self.assertIsNone(j["working_hours"])
        self.assertEqual(j["required_skills"], [])

    def test_html_description_stripped(self):
        j = job(description="<p>Remote &amp; <b>Python</b></p><ul><li>3+ years experience</li></ul>")
        self.assertNotIn("<", j["description"])
        self.assertIn("&", j["description"])

    def test_canonical_url_drops_tracking(self):
        self.assertEqual(canonical_url("https://www.Example.com/jobs/1/?utm_source=x&id=2&gh_src=y"),
                         "https://example.com/jobs/1?id=2")


class SalaryParsing(unittest.TestCase):
    def test_formats(self):
        cases = {
            "$3,000 - $4,000 per month": (3000, 4000, "USD", "month"),
            "£40k-£50k a year": (40000, 50000, "GBP", "year"),
            "USD 25/hr": (25, 25, "USD", "hour"),
            "40-50k EUR annually": (40000, 50000, "EUR", "year"),
            "LKR 250,000 monthly": (250000, 250000, "LKR", "month"),
        }
        for text, exp in cases.items():
            s = parse_salary(text)
            self.assertEqual((s["min"], s["max"], s["currency"], s["period"]), exp, text)

    def test_uncertain_when_unknown(self):
        s = parse_salary("80,000")
        self.assertTrue(s["uncertain"])
        self.assertIsNone(s["currency"])
        self.assertIsNone(parse_salary("competitive"))

    def test_normalise_period_and_currency(self):
        self.assertEqual(normalise(60000, "USD", "year", to_currency="USD", to_period="month")["value"], 5000)
        r = normalise(4000, "GBP", "month", to_currency="USD", to_period="month")
        self.assertTrue(r["approximate"])
        self.assertAlmostEqual(r["value"], 5080, delta=1)
        self.assertIsNone(normalise(100, None, "month", to_currency="USD", to_period="month")["value"])


class Duplicates(unittest.TestCase):
    def test_same_url_different_tracking(self):
        a = job(url="https://jobs.lever.co/acme/1?utm_source=li")
        b = job(url="https://jobs.lever.co/acme/1", source="remotive")
        self.assertTrue(is_duplicate(a, b)[0])

    def test_same_company_title_across_boards(self):
        a = job(company="Acme Inc.", title="Sr. Frontend Developer (Remote)", url="https://remotive.com/1", source="remotive")
        b = job(company="ACME", title="Senior Frontend Developer", url="https://jobs.lever.co/acme/9")
        self.assertTrue(is_duplicate(a, b)[0])

    def test_different_roles_not_duplicates(self):
        a = job(title="Frontend Developer")
        b = job(title="Data Engineer", url="https://jobs.lever.co/acme/2", description="Spark and Airflow pipelines.")
        self.assertFalse(is_duplicate(a, b)[0])
        c = job(company="Other Co", url="https://x.com/3")
        self.assertFalse(is_duplicate(a, c)[0])

    def test_deduplicate_prefers_official_and_merges_sources(self):
        agg = job(url="https://remotive.com/1", source="remotive", salary=None)
        official = job(url="https://jobs.lever.co/acme/1", source="lever")
        unique, log = deduplicate([agg, official])
        self.assertEqual(len(unique), 1)
        self.assertEqual(unique[0]["source"], "lever")
        self.assertEqual(len(unique[0]["sources_seen"]), 2)
        self.assertEqual(len(log), 1)

    def test_jobdb_upsert_dedupes_and_tracks_changes(self):
        with tempfile.TemporaryDirectory() as d:
            db = JobDB(Store(d))
            _, a1 = db.upsert(job())
            _, a2 = db.upsert(job(url="https://remotive.com/77", source="remotive"))
            rec, a3 = db.upsert(job(salary="$5,000 - $6,000 per month"))
            self.assertEqual(a1, "inserted")
            self.assertTrue(a2.startswith("duplicate_of"))
            self.assertEqual(a3, "merged")
            self.assertEqual(rec["salary"]["max"], 6000)
            self.assertEqual(rec["history"][-1]["event"], "content_changed")
            self.assertEqual(len(db.all()), 1)
