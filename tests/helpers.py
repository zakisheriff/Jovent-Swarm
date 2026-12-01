import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from jovent import profile as P  # noqa: E402
from jovent.jobs import normalize_job  # noqa: E402
from jovent.resume import parse_resume_text  # noqa: E402
from jovent.storage import Store  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


class TempStoreCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = Store(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def make_profile(self, **prefs) -> dict:
        text = (FIXTURES / "resume.md").read_text()
        prof = P.from_extraction(parse_resume_text(text, "resume.md"), "cand_test")
        for path in P.pending_confirmations(prof):
            P.confirm(prof, path)
        prof["preferences"].update({
            "target_titles": ["Frontend Developer", "Full Stack Developer"],
            "work_arrangements": ["remote"],
            "employment_types": ["full_time"],
            "salary": {"minimum": 2000, "preferred": 3500, "currency": "USD", "period": "month"},
            "timezone": "UTC+5:30",
        })
        prof["preferences"].update(prefs)
        P.save(self.store, prof)
        return prof


def job(**kw) -> dict:
    raw = {
        "title": "Frontend Developer", "company": "Acme Inc", "url": "https://jobs.lever.co/acme/1",
        "description": "Full-time remote role. 2+ years of experience with React, TypeScript and Next.js. "
                       "Nice to have: Docker.",
        "salary": "$3,000 - $4,000 per month", "location": "Remote", "timezone": "UTC+8",
    }
    source = kw.pop("source", "lever")
    raw.update(kw)
    return normalize_job(raw, source=source)


def load_fixture(name: str):
    return json.loads((FIXTURES / name).read_text())
