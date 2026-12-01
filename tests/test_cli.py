import contextlib
import io
import json

from helpers import FIXTURES, TempStoreCase
from jovent.cli import main


class CLI(TempStoreCase):
    def run_cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["--home", str(self.store.home), *args])
        out = buf.getvalue()
        try:
            return code, json.loads(out)
        except json.JSONDecodeError:
            return code, out

    def test_onboarding_and_answer_flow(self):
        code, res = self.run_cli("profile", "import", str(FIXTURES / "resume.md"))
        self.assertEqual(code, 0)
        self.assertIn("professional.technical_skills", res["needs_confirmation"])
        code, _ = self.run_cli("profile", "set", "--path", "preferences.work_arrangements", "--value", '["remote"]')
        self.assertEqual(code, 0)
        code, res = self.run_cli("profile", "set", "--path", "preferences.work_arrangements", "--value", '["mars"]')
        self.assertEqual(code, 2)
        code, res = self.run_cli("profile", "confirm", "--path", "all")
        self.assertGreater(res["confirmed_values"], 10)
        code, view = self.run_cli("profile", "view", "--role", "job-discovery")
        self.assertNotIn("@", json.dumps(view))
        code, res = self.run_cli("answers", "lookup", "--question", "Notice period?")
        self.assertFalse(res["found"])
        code, rec = self.run_cli("answers", "add", "--question", "What is your notice period?", "--answer", "2 weeks", "--type", "availability")
        self.assertFalse(rec["verified"])
        self.run_cli("answers", "verify", "--id", rec["id"])
        code, res = self.run_cli("answers", "lookup", "--question", "notice period")
        self.assertEqual(res["answer"], "2 weeks")
        code, out = self.run_cli("profile", "show")
        self.assertIn("✅", out)
        code, res = self.run_cli("profile", "delete")
        self.assertEqual(code, 2)
        code, res = self.run_cli("profile", "delete", "--yes")
        self.assertEqual(self.store.list("profiles"), [])
        self.assertEqual(self.store.list("answer_banks"), [])

    def test_doctor(self):
        code, res = self.run_cli("doctor")
        self.assertEqual(res["product"], "Jovent Swarm")


class StartCommand(CLI):
    def test_five_answers_build_profile(self):
        code, res = self.run_cli("start", "--resume", str(FIXTURES / "resume.md"), "--jobs", "Frontend Developer, React Developer",
                                 "--work", "remote or hybrid", "--pay", "$3,000 per month", "--countries", "UK, UAE", "--no-search")
        self.assertEqual(code, 0)
        s = res["profile_summary"]
        self.assertEqual(s["looking_for"], ["Frontend Developer", "React Developer"])
        self.assertEqual(s["work"], ["remote", "hybrid"])
        self.assertEqual(s["countries"], ["UK", "UAE"])
        self.assertEqual(s["pay"], "3,000 USD/month")
        self.assertIn("react", s["top_skills"])
        prefs = self.store.read("profiles", res["candidate_id"])["preferences"]
        self.assertEqual(prefs["salary"]["minimum"], 3000)

    def test_any_and_skip(self):
        code, res = self.run_cli("start", "--resume", str(FIXTURES / "resume.md"), "--jobs", "Data Analyst",
                                 "--work", "any", "--pay", "skip", "--countries", "anywhere", "--no-search")
        self.assertEqual(code, 0)
        self.assertEqual(res["profile_summary"]["work"], ["any"])
        self.assertEqual(res["profile_summary"]["pay"], "not set")

    def test_unclear_answers_ask_again(self):
        for args in (["--pay", "3000"], ["--work", "underwater"]):
            base = {"--jobs": "Dev", "--work": "remote", "--pay": "skip"}
            base.update(dict(zip(args[::2], args[1::2])))
            flat = [x for kv in base.items() for x in kv]
            code, res = self.run_cli("start", "--resume", str(FIXTURES / "resume.md"), *flat, "--no-search")
            self.assertEqual(code, 2, args)
            self.assertTrue(res.get("ask_user_again"), args)


class StartRolesAndPay(CLI):
    def test_real_world_answer(self):
        code, res = self.run_cli("start", "--resume", str(FIXTURES / "resume.md"),
                                 "--jobs", "web developer, frontend developer, se, ml, app developer or wtv u find best with my resume",
                                 "--pay", "1-5k usd", "--countries", "usa, uk, qatar, uae", "--no-search")
        self.assertEqual(code, 0)
        s = res["profile_summary"]
        for role in ("Web Developer", "Frontend Developer", "Software Engineer", "Machine Learning Engineer", "App Developer"):
            self.assertIn(role, s["looking_for"])
        self.assertIn("Full Stack Developer", s["suggested_from_resume"])
        self.assertEqual(s["countries"], ["USA", "UK", "Qatar", "UAE"])
        self.assertEqual(s["pay"], "1,000-5,000 USD/month (period assumed, confirm)")
        prefs = self.store.read("profiles", res["candidate_id"])["preferences"]
        self.assertEqual(prefs["salary"], {"minimum": 1000, "preferred": 5000, "currency": "USD", "period": "month"})

    def test_no_roles_means_best_fit_from_resume(self):
        code, res = self.run_cli("start", "--resume", str(FIXTURES / "resume.md"), "--no-search")
        self.assertEqual(code, 0)
        self.assertTrue(res["profile_summary"]["looking_for"])
        self.assertEqual(res["profile_summary"]["looking_for"], res["profile_summary"]["suggested_from_resume"])

    def test_yearly_pay_inferred(self):
        code, res = self.run_cli("start", "--resume", str(FIXTURES / "resume.md"), "--jobs", "Developer",
                                 "--pay", "60k gbp", "--no-search")
        self.assertIn("GBP/year (period assumed", res["profile_summary"]["pay"])


class StartCount(CLI):
    def test_count_parsing(self):
        from jovent.cli import _count
        self.assertEqual(_count("100 jobs"), 100)
        self.assertEqual(_count("50"), 50)
        self.assertEqual(_count("any"), 30)
        self.assertEqual(_count("5000"), 300)

    def test_count_in_summary(self):
        code, res = self.run_cli("start", "--resume", str(FIXTURES / "resume.md"), "--jobs", "Developer",
                                 "--count", "100 jobs", "--no-search")
        self.assertEqual(res["profile_summary"]["jobs_wanted"], 100)
