from datetime import date, timedelta

from helpers import TempStoreCase, job
from jovent.applications import Applications, ApprovalError, TransitionError
from jovent.jobs import normalize_job


class ApplicationFlow(TempStoreCase):
    def setUp(self):
        super().setUp()
        self.apps = Applications(self.store)
        self.job = job()
        self.app = self.apps.ensure("cand_test", self.job, {"overall": 80})

    def ready_package(self, mode="apply"):
        a = self.app["application_id"]
        self.apps.decide(a, self.job, "approve")
        self.apps.start_preparing(a, self.job, mode)
        self.apps.attach_document(a, "resume", "/tmp/r.md", "resume v1")
        self.apps.set_answers(a, [{"question": "Notice?", "answer": "Immediately"}], [])
        self.apps.record_quality_review(a, True, [])
        pkg = self.apps.request_submission_approval(a, self.job)
        return a, pkg

    def test_one_application_per_job(self):
        again = self.apps.ensure("cand_test", job(url="https://jobs.lever.co/acme/1?utm_source=x"))
        self.assertEqual(again["application_id"], self.app["application_id"])
        self.assertEqual(len(self.apps.all()), 1)

    def test_cannot_prepare_without_approval_or_in_discover_mode(self):
        a = self.app["application_id"]
        with self.assertRaises(ApprovalError):
            self.apps.start_preparing(a, self.job, "prepare")
        self.apps.decide(a, self.job, "approve")
        with self.assertRaises(ApprovalError):
            self.apps.start_preparing(a, self.job, "discover")

    def test_job_change_voids_approval(self):
        a = self.app["application_id"]
        self.apps.decide(a, self.job, "approve")
        changed = job(salary="$1,000 per month")
        with self.assertRaises(ApprovalError):
            self.apps.start_preparing(a, changed, "prepare")
        self.assertEqual(self.apps.get(a)["status"], "matched")
        self.assertIsNone(self.apps.get(a)["job_approval"])

    def test_submission_requires_final_approval_of_exact_package(self):
        a, pkg = self.ready_package()
        ok, reasons = self.apps.can_submit(self.apps.get(a), self.job, "apply")
        self.assertFalse(ok)
        self.assertIn("no final submission approval from the user", reasons)
        with self.assertRaises(ApprovalError):
            self.apps.approve_submission(a, "wrong-hash")
        self.apps.approve_submission(a, pkg["package_hash"])
        ok, _ = self.apps.can_submit(self.apps.get(a), self.job, "apply")
        self.assertTrue(ok)

    def test_package_change_after_approval_voids_it(self):
        a, pkg = self.ready_package()
        self.apps.approve_submission(a, pkg["package_hash"])
        self.apps.attach_document(a, "cover_letter", "/tmp/c.md", "new letter")
        ok, reasons = self.apps.can_submit(self.apps.get(a), self.job, "apply")
        self.assertFalse(ok)
        self.assertTrue(any("final" in r for r in reasons))

    def test_mode_gate(self):
        a, pkg = self.ready_package(mode="prepare")
        self.apps.approve_submission(a, pkg["package_hash"])
        with self.assertRaises(ApprovalError):
            self.apps.begin_submission(a, self.job, "prepare")

    def test_missing_answers_and_failed_review_block(self):
        a = self.app["application_id"]
        self.apps.decide(a, self.job, "approve")
        self.apps.start_preparing(a, self.job, "apply")
        self.apps.set_answers(a, [], [{"question": "Salary?"}])
        self.assertEqual(self.apps.get(a)["status"], "awaiting_user_input")
        with self.assertRaises(ApprovalError):
            self.apps.request_submission_approval(a, self.job)
        self.apps.set_answers(a, [{"question": "Salary?", "answer": "3500 USD/month"}], [])
        self.apps.record_quality_review(a, False, ["fabricated skill"])
        with self.assertRaises(ApprovalError):
            self.apps.request_submission_approval(a, self.job)

    def test_confirmed_submission_and_no_duplicate_submit(self):
        a, pkg = self.ready_package()
        self.apps.approve_submission(a, pkg["package_hash"])
        att = self.apps.begin_submission(a, self.job, "apply")
        with self.assertRaises(ApprovalError):  # in-flight attempt blocks a second click
            self.apps.begin_submission(a, self.job, "apply")
        rec = self.apps.record_submission(a, att["attempt_id"], "confirmation_page", "Thanks! Ref #A123")
        self.assertEqual(rec["status"], "submitted")
        self.assertEqual(rec["follow_up_date"], (date.today() + timedelta(days=7)).isoformat())
        with self.assertRaises(ApprovalError):
            self.apps.begin_submission(a, self.job, "apply")

    def test_unconfirmed_submission_never_marked_submitted(self):
        a, pkg = self.ready_package()
        self.apps.approve_submission(a, pkg["package_hash"])
        att = self.apps.begin_submission(a, self.job, "apply")
        rec = self.apps.record_submission(a, att["attempt_id"], "confirmation_page", "")
        self.assertEqual(rec["status"], "submission_unconfirmed")
        self.assertIsNone(rec["submission"])
        with self.assertRaises(ApprovalError):
            self.apps.begin_submission(a, self.job, "apply")  # no automatic retry
        with self.assertRaises(ApprovalError):
            self.apps.confirm_unconfirmed(a, "confirmation_email", " ")
        self.assertEqual(self.apps.confirm_unconfirmed(a, "confirmation_email", "Email 'Application received'")["status"], "submitted")

    def test_record_requires_begin(self):
        a, pkg = self.ready_package()
        with self.assertRaises(ApprovalError):
            self.apps.record_submission(a, "forged", "confirmation_page", "ok")

    def test_tracking_transitions(self):
        a, pkg = self.ready_package()
        with self.assertRaises(TransitionError):
            self.apps.update_status(a, "submitted")
        with self.assertRaises(TransitionError):
            self.apps.update_status(a, "offer")
        self.apps.approve_submission(a, pkg["package_hash"])
        att = self.apps.begin_submission(a, self.job, "apply")
        self.apps.record_submission(a, att["attempt_id"], "ats_reference", "GH-99")
        self.apps.update_status(a, "interview", "Call with recruiter", follow_up_date=date.today().isoformat(),
                                recruiter={"name": "Pat"})
        self.assertEqual(len(self.apps.due_follow_ups()), 1)
        self.apps.update_status(a, "offer")
        self.apps.update_status(a, "accepted")
        with self.assertRaises(TransitionError):
            self.apps.update_status(a, "withdrawn")
        audit = [e["event"] for e in self.store.audit_entries()]
        self.assertIn("application.final_approval", audit)
