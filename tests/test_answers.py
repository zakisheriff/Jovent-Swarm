from helpers import TempStoreCase
from jovent.answers import AnswerBank, ValidationError, classify


class AnswerBankTests(TempStoreCase):
    def bank(self):
        return AnswerBank(self.store, "cand_test")

    def test_missing_then_recorded_then_reused(self):
        b = self.bank()
        res = b.resolve(["What is your notice period?", "Do you have a GitHub profile?"])
        self.assertEqual(len(res["missing"]), 2)
        self.assertEqual(res["missing"][0]["sensitive_category"], "availability")
        rec = b.record("What is your notice period?", "Immediately available", "availability")
        self.assertFalse(rec["verified"])  # sensitive → needs confirmation
        self.assertIsNone(b.lookup("Notice period?"))
        b.verify(rec["id"])
        hit = AnswerBank(self.store, "cand_test").lookup("What's your notice period")  # new instance: persisted
        self.assertEqual(hit["answer"], "Immediately available")
        self.assertTrue(hit["verified"])
        self.assertIsNotNone(hit["last_confirmed"])

    def test_plain_answers_verified_and_similarity_threshold(self):
        b = self.bank()
        b.record("Do you have a GitHub profile?", "yes", "boolean")
        self.assertIs(b.lookup("Do you have a GitHub profile")["answer"], True)
        self.assertIsNone(b.lookup("Describe your biggest weakness"))

    def test_validation(self):
        b = self.bank()
        for args in [("Age?", "abc", "number"), ("Start?", "next week", "date"), ("Q", "", "text"),
                     ("Remote?", "maybe", "boolean"), ("Level?", "God", "choice"), ("Salary?", "lots", "salary")]:
            with self.assertRaises(ValidationError):
                b.record(*args, options=["Junior", "Mid"] if args[2] == "choice" else None)
        rec = b.record("What are your salary expectations?", {"amount": 3500, "currency": "USD", "period": "month"}, "salary")
        self.assertEqual(rec["sensitive_category"], "salary")
        self.assertEqual(b.record("Start date?", "2027-01-15", "date")["answer"], "2027-01-15")

    def test_edit_reverify_and_delete(self):
        b = self.bank()
        rec = b.record("Are you willing to relocate?", "No", "relocation")
        b.verify(rec["id"])
        edited = b.edit(rec["id"], "Yes, within Asia")
        self.assertFalse(edited["verified"])  # sensitive edit needs reconfirmation
        self.assertTrue(b.delete(rec["id"]))
        self.assertEqual(b.all(), [])

    def test_upsert_same_question(self):
        b = self.bank()
        b.record("Portfolio URL?", "https://a.dev")
        b.record("Portfolio URL?", "https://b.dev")
        self.assertEqual(len(b.all()), 1)
        self.assertEqual(b.all()[0]["answer"], "https://b.dev")

    def test_classify(self):
        self.assertEqual(classify("Will you now or in the future require visa sponsorship?"), "work_authorization")
        self.assertIsNone(classify("Why do you want to join us?"))
