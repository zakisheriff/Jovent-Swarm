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
