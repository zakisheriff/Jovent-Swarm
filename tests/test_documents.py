from helpers import TempStoreCase, job
from jovent.documents import check_claims, fact_pack, save_document, tailor_resume


class Documents(TempStoreCase):
    def test_fact_pack_excludes_unconfirmed(self):
        from jovent import profile as P
        from helpers import FIXTURES, parse_resume_text
        prof = P.from_extraction(parse_resume_text((FIXTURES / "resume.md").read_text()))
        self.assertEqual(fact_pack(prof)["skills"], [])
        self.assertIn("react", fact_pack(prof, include_unconfirmed=True)["skills"])

    def test_tailored_resume_prioritises_relevant_and_adds_nothing(self):
        prof = self.make_profile()
        j = job(description="Remote. 2+ years Python and PostgreSQL.")
        md = tailor_resume(prof, j)
        skills_line = md.split("## Skills\n")[1].splitlines()[0]
        self.assertTrue(skills_line.startswith(("python", "postgresql")))
        self.assertTrue(check_claims(md, prof, j)["passed"], check_claims(md, prof, j)["issues"])

    def test_fabrication_detected(self):
        prof = self.make_profile()
        j = job(description="Remote. Kubernetes and Go.")
        bad = ("I have 8 years of experience with Kubernetes and increased revenue by 300%. "
               "I led a team of 12. [Company Name]")
        res = check_claims(bad, prof, j)
        types = {i["type"] for i in res["issues"]}
        self.assertFalse(res["passed"])
        self.assertTrue({"unsupported_skill", "unsupported_number", "inflated_experience", "placeholder"} <= types)

    def test_supported_numbers_pass_and_generic_phrases_warn(self):
        prof = self.make_profile()
        txt = "At Brightlabs I cut page load time by 40% with React and Next.js. I thrive in a fast-paced environment."
        res = check_claims(txt, prof, job())
        self.assertTrue(res["passed"])
        self.assertIn("generic_phrase", {i["type"] for i in res["issues"]})

    def test_documents_versioned_not_overwritten(self):
        p1 = save_document(self.store, "cand_test", "job_1", "resume", "v1")
        p2 = save_document(self.store, "cand_test", "job_1", "resume", "v2")
        self.assertNotEqual(p1, p2)
        self.assertEqual(p1.read_text(), "v1")
