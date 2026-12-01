import zipfile

from helpers import FIXTURES, P, TempStoreCase, parse_resume_text
from jovent.resume import ExtractionError, estimate_years_experience, extract_text
import datetime as dt


class ResumeExtraction(TempStoreCase):
    def test_markdown_resume_sections_and_contacts(self):
        ext = parse_resume_text((FIXTURES / "resume.md").read_text())
        self.assertEqual(ext["personal"]["full_name"]["value"], "Alex Rivera")
        self.assertEqual(ext["personal"]["email"]["value"], "alex.rivera@example.com")
        self.assertIn("github.com/alexrivera-dev", ext["personal"]["github"]["value"])
        self.assertEqual(ext["personal"]["portfolio"]["value"], "https://alexrivera.dev")
        skills = [s["value"] for s in ext["professional"]["technical_skills"]]
        for s in ("react", "next.js", "node.js", "postgresql", "python"):
            self.assertIn(s, skills)
        self.assertNotIn("go", skills)
        self.assertTrue(all(f["provenance"] == "ai_extracted" for f in ext["professional"]["technical_skills"]))
        self.assertEqual({"summary", "experience", "education", "skills", "projects"} - set(ext["sections_found"]), set())

    def test_docx_extraction(self):
        path = self.store.home / "cv.docx"
        body = "".join(f"<w:p><w:r><w:t>{line}</w:t></w:r></w:p>" for line in
                       ["Sam Lee", "sam@example.com", "Skills", "Python, Django, SQL"])
        xml = ('<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
               f"<w:body>{body}</w:body></w:document>")
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("word/document.xml", xml)
        text = extract_text(path)
        ext = parse_resume_text(text)
        self.assertEqual(ext["personal"]["email"]["value"], "sam@example.com")
        self.assertIn("django", [s["value"] for s in ext["professional"]["technical_skills"]])

    def test_unsupported_and_missing(self):
        bad = self.store.home / "cv.exe"
        bad.write_text("x")
        with self.assertRaises(ExtractionError):
            extract_text(bad)
        with self.assertRaises(ExtractionError):
            extract_text(self.store.home / "nope.pdf")

    def test_years_experience_merges_overlaps(self):
        text = "Dev — A (Jan 2020 - Dec 2021)\nDev — B (Jun 2021 - Dec 2022)"
        self.assertEqual(estimate_years_experience(text, dt.date(2026, 1, 1)), 3.0)

    def test_original_file_unchanged(self):
        before = (FIXTURES / "resume.md").read_bytes()
        extract_text(FIXTURES / "resume.md")
        self.assertEqual(before, (FIXTURES / "resume.md").read_bytes())


class ProfileValidation(TempStoreCase):
    def test_provenance_and_confirmation(self):
        prof = P.from_extraction(parse_resume_text((FIXTURES / "resume.md").read_text()))
        self.assertIn("professional.technical_skills", P.pending_confirmations(prof))
        self.assertEqual(P.get(prof, "professional.technical_skills", facts_only=True), [])
        P.confirm(prof, "professional.technical_skills")
        self.assertIn("react", P.get(prof, "professional.technical_skills", facts_only=True))

    def test_inferred_values_never_returned(self):
        prof = P.new_profile()
        prof["personal"]["country"] = P.field("Sri Lanka", "inferred", 0.3)
        self.assertIsNone(P.get(prof, "personal.country"))
        self.assertIsNone(P.view_for(prof, "application-assistant")["personal"]["country"])

    def test_validation_errors(self):
        prof = P.new_profile()
        prof["preferences"]["work_arrangements"] = ["moon"]
        prof["preferences"]["salary"] = {"minimum": 1000, "preferred": None, "currency": None, "period": None}
        prof["matching"]["weights"]["skills"] = 50
        errs = " ".join(P.validate(prof)["errors"])
        self.assertIn("work_arrangements", errs)
        self.assertIn("salary", errs)
        self.assertIn("sum to 100", errs)
        self.assertTrue(P.validate(P.new_profile())["valid"])

    def test_least_privilege_view_hides_identity(self):
        prof = self.make_profile()
        view = P.view_for(prof, "job-discovery")
        blob = str(view)
        self.assertNotIn("alex.rivera@example.com", blob)
        self.assertNotIn("Alex Rivera", blob)
        self.assertIn("react", view["professional.technical_skills"])

    def test_preferences_stored_raw(self):
        prof = P.new_profile()
        P.set_value(prof, "preferences.target_titles", ["Data Analyst"])
        self.assertEqual(prof["preferences"]["target_titles"], ["Data Analyst"])

    def test_persistence_roundtrip(self):
        prof = self.make_profile()
        self.assertEqual(P.load(self.store)["candidate_id"], prof["candidate_id"])
