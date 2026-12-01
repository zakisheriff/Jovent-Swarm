"""Application lifecycle: approvals bound to content hashes, idempotent submission, tracking.

Hard invariants (enforced in code, covered by tests):

1. No application is created for preparation without a job approval whose ``content_hash`` matches
   the job's current content. A material change to the job voids the approval.
2. No submission without a *final* approval bound to the exact package hash (job + resume +
   cover letter + answers), in ``apply`` mode, after a passing quality review.
3. One application per candidate × job (idempotency key). A submission attempt is recorded
   *before* the submit click; an attempt without confirmation is never retried automatically.
4. ``submitted`` requires confirmation evidence; otherwise the status is ``submission_unconfirmed``.
"""

from __future__ import annotations

from datetime import date, timedelta

from .storage import Store, now_iso, stable_hash

STATUSES = ("discovered", "matched", "saved", "approved", "preparing", "awaiting_user_input",
            "awaiting_submission_approval", "submitted", "submission_unconfirmed", "interview",
            "assessment", "rejected", "withdrawn", "offer", "accepted")
TERMINAL = {"rejected", "withdrawn", "accepted"}
TRANSITIONS = {
    "discovered": {"matched", "saved", "approved", "withdrawn"},
    "matched": {"saved", "approved", "withdrawn"},
    "saved": {"matched", "approved", "withdrawn"},
    "approved": {"preparing", "matched", "withdrawn"},
    "preparing": {"awaiting_user_input", "awaiting_submission_approval", "matched", "withdrawn"},
    "awaiting_user_input": {"preparing", "awaiting_submission_approval", "matched", "withdrawn"},
    "awaiting_submission_approval": {"preparing", "awaiting_user_input", "submitted", "submission_unconfirmed", "matched", "withdrawn"},
    "submission_unconfirmed": {"submitted", "awaiting_submission_approval", "withdrawn"},
    "submitted": {"interview", "assessment", "rejected", "offer", "withdrawn"},
    "assessment": {"interview", "rejected", "offer", "withdrawn"},
    "interview": {"interview", "assessment", "rejected", "offer", "withdrawn"},
    "offer": {"accepted", "rejected", "withdrawn"},
    "rejected": set(), "withdrawn": set(), "accepted": set(),
}
CONFIRMATION_TYPES = ("confirmation_page", "confirmation_email", "ats_reference", "user_confirmed")


class ApprovalError(PermissionError):
    pass


class TransitionError(ValueError):
    pass


def idempotency_key(candidate_id: str, job: dict) -> str:
    return stable_hash([candidate_id, job.get("canonical_url") or job.get("fingerprint")], 20)


class Applications:
    def __init__(self, store: Store):
        self.store = store

    # ---- persistence -------------------------------------------------
    def get(self, application_id: str) -> dict | None:
        return self.store.read("applications", application_id)

    def all(self, candidate_id: str | None = None) -> list[dict]:
        apps = self.store.all("applications")
        return [a for a in apps if candidate_id is None or a["candidate_id"] == candidate_id]

    def _save(self, app: dict) -> dict:
        app["updated_at"] = now_iso()
        self.store.write("applications", app["application_id"], app)
        return app

    def _transition(self, app: dict, to: str, note: str | None = None) -> None:
        if to not in STATUSES:
            raise TransitionError(f"unknown status {to}")
        if to not in TRANSITIONS[app["status"]]:
            raise TransitionError(f"cannot move {app['status']} → {to}")
        app["history"].append({"at": now_iso(), "from": app["status"], "to": to, "note": note})
        app["status"] = to
        self.store.audit("application.status", application_id=app["application_id"], to=to, note=note)

    # ---- creation & job approval -------------------------------------
    def ensure(self, candidate_id: str, job: dict, match: dict | None = None) -> dict:
        """Get-or-create the single application record for candidate × job."""
        key = idempotency_key(candidate_id, job)
        app_id = f"app_{key}"
        with self.store.lock(f"app-{app_id}"):
            app = self.get(app_id)
            if app:
                return app
            app = {
                "application_id": app_id, "idempotency_key": key, "candidate_id": candidate_id,
                "job_id": job["job_id"], "company": job.get("company"), "position": job.get("title"),
                "application_url": job.get("apply_url") or job.get("url"),
                "status": "matched" if match else "discovered", "match": match,
                "job_approval": None, "documents": {}, "answers_used": [], "missing_fields": [],
                "quality_review": None, "final_approval": None, "submission_attempts": [],
                "submission": None, "follow_up_date": None, "recruiter": None, "notes": [],
                "history": [{"at": now_iso(), "to": "matched" if match else "discovered"}],
                "created_at": now_iso(), "updated_at": now_iso(),
            }
            self._save(app)
            self.store.audit("application.created", application_id=app_id, job_id=job["job_id"])
            return app

    def decide(self, app_id: str, job: dict, decision: str, approved_by: str = "user") -> dict:
        """User decision on a discovered job: approve | save | reject(=withdraw interest)."""
        app = self._require(app_id)
        if decision == "approve":
            app["job_approval"] = {"content_hash": job["content_hash"], "approved_at": now_iso(), "approved_by": approved_by,
                                   "summary": {"title": job.get("title"), "company": job.get("company"),
                                               "salary": job.get("salary"), "apply_url": job.get("apply_url")}}
            if app["status"] != "approved":
                self._transition(app, "approved", "job approved by user")
        elif decision == "save":
            self._transition(app, "saved")
        elif decision == "reject":
            self._transition(app, "withdrawn", "job rejected by user")
        else:
            raise ValueError("decision must be approve | save | reject")
        return self._save(app)

    def check_job_approval(self, app: dict, job: dict) -> None:
        appr = app.get("job_approval")
        if not appr:
            raise ApprovalError("job has not been approved by the user")
        if appr["content_hash"] != job["content_hash"]:
            raise ApprovalError("job details changed after approval — show the changes and ask the user to re-approve")

    # ---- preparation ---------------------------------------------------
    def start_preparing(self, app_id: str, job: dict, mode: str) -> dict:
        if mode not in ("prepare", "apply"):
            raise ApprovalError(f"mode {mode!r} does not allow preparing applications")
        app = self._require(app_id)
        try:
            self.check_job_approval(app, job)
        except ApprovalError:
            if app["status"] != "matched" and "matched" in TRANSITIONS[app["status"]]:
                self._transition(app, "matched", "approval voided: job content changed")
                app["job_approval"] = None
                self._save(app)
            raise
        if app["status"] == "approved":
            self._transition(app, "preparing")
        return self._save(app)

    def attach_document(self, app_id: str, kind: str, path: str, content: str) -> dict:
        app = self._require(app_id)
        app["documents"][kind] = {"path": path, "sha256": stable_hash(content, 64), "attached_at": now_iso()}
        self._invalidate_final_approval(app, f"{kind} changed")
        return self._save(app)

    def set_answers(self, app_id: str, answers: list[dict], missing: list[dict]) -> dict:
        app = self._require(app_id)
        app["answers_used"], app["missing_fields"] = answers, missing
        self._invalidate_final_approval(app, "answers changed")
        if missing and app["status"] in ("preparing", "awaiting_submission_approval"):
            self._transition(app, "awaiting_user_input", f"{len(missing)} answers needed")
        elif not missing and app["status"] == "awaiting_user_input":
            self._transition(app, "preparing", "all answers available")
        return self._save(app)

    def record_quality_review(self, app_id: str, passed: bool, issues: list[str]) -> dict:
        app = self._require(app_id)
        app["quality_review"] = {"passed": passed, "issues": issues, "at": now_iso(), "package_hash": self.package_hash(app)}
        return self._save(app)

    @staticmethod
    def package_hash(app: dict) -> str:
        return stable_hash({
            "job_approval": (app.get("job_approval") or {}).get("content_hash"),
            "documents": {k: v["sha256"] for k, v in sorted(app["documents"].items())},
            "answers": app["answers_used"],
        }, 24)

    def _invalidate_final_approval(self, app: dict, why: str) -> None:
        if app.get("final_approval"):
            app["final_approval"] = None
            app["notes"].append({"at": now_iso(), "note": f"final approval voided: {why}"})

    def request_submission_approval(self, app_id: str, job: dict) -> dict:
        """Move to awaiting_submission_approval and return the exact package the user must approve."""
        app = self._require(app_id)
        self.check_job_approval(app, job)
        if app["missing_fields"]:
            raise ApprovalError(f"{len(app['missing_fields'])} required answers still missing")
        qr = app.get("quality_review")
        if not qr or not qr["passed"] or qr["package_hash"] != self.package_hash(app):
            raise ApprovalError("a passing quality review of the current package is required first")
        if app["status"] != "awaiting_submission_approval":
            self._transition(app, "awaiting_submission_approval")
        self._save(app)
        return {"application_id": app_id, "package_hash": self.package_hash(app), "company": app["company"],
                "position": app["position"], "application_url": app["application_url"],
                "documents": app["documents"], "answers": app["answers_used"]}

    def approve_submission(self, app_id: str, package_hash: str, approved_by: str = "user", batch_id: str | None = None) -> dict:
        app = self._require(app_id)
        if app["status"] != "awaiting_submission_approval":
            raise ApprovalError(f"application is {app['status']}, not awaiting submission approval")
        if package_hash != self.package_hash(app):
            raise ApprovalError("package changed since it was shown to the user — re-present it for approval")
        app["final_approval"] = {"package_hash": package_hash, "approved_at": now_iso(), "approved_by": approved_by, "batch_id": batch_id}
        self.store.audit("application.final_approval", application_id=app_id, batch_id=batch_id)
        return self._save(app)

    # ---- submission ----------------------------------------------------
    def can_submit(self, app: dict, job: dict, mode: str) -> tuple[bool, list[str]]:
        reasons = []
        if mode != "apply":
            reasons.append(f"mode is {mode!r}; only APPLY mode may submit")
        if app["status"] in ("submitted",) or app.get("submission"):
            reasons.append("already submitted (idempotency)")
        if app["status"] == "submission_unconfirmed" or any(a.get("outcome") is None for a in app["submission_attempts"]):
            reasons.append("a previous submission attempt is unconfirmed — ask the user to check before retrying")
        try:
            self.check_job_approval(app, job)
        except ApprovalError as e:
            reasons.append(str(e))
        fa = app.get("final_approval")
        if not fa:
            reasons.append("no final submission approval from the user")
        elif fa["package_hash"] != self.package_hash(app):
            reasons.append("final approval does not match the current package")
        qr = app.get("quality_review")
        if not qr or not qr["passed"]:
            reasons.append("quality review has not passed")
        if app["missing_fields"]:
            reasons.append("required answers missing")
        return not reasons, reasons

    def begin_submission(self, app_id: str, job: dict, mode: str) -> dict:
        """Call immediately BEFORE clicking submit. Raises if any gate fails."""
        with self.store.lock(f"app-{app_id}"):
            app = self._require(app_id)
            ok, reasons = self.can_submit(app, job, mode)
            if not ok:
                self.store.audit("application.submit_blocked", application_id=app_id, reasons=reasons)
                raise ApprovalError("; ".join(reasons))
            attempt = {"attempt_id": stable_hash([app_id, now_iso(), len(app["submission_attempts"])], 12),
                       "started_at": now_iso(), "package_hash": self.package_hash(app), "outcome": None}
            app["submission_attempts"].append(attempt)
            self._save(app)
            return attempt

    def record_submission(self, app_id: str, attempt_id: str, confirmation_type: str | None, evidence: str | None) -> dict:
        app = self._require(app_id)
        attempt = next((a for a in app["submission_attempts"] if a["attempt_id"] == attempt_id), None)
        if attempt is None:
            raise ApprovalError("unknown submission attempt — submissions must start with begin_submission")
        confirmed = bool(confirmation_type in CONFIRMATION_TYPES and evidence and evidence.strip())
        attempt["outcome"] = "confirmed" if confirmed else "unconfirmed"
        attempt["finished_at"] = now_iso()
        if confirmed:
            app["submission"] = {"submitted_at": now_iso(), "confirmation_type": confirmation_type,
                                 "evidence": evidence[:1000], "resume_version": app["documents"].get("resume"),
                                 "cover_letter_version": app["documents"].get("cover_letter"),
                                 "answers_used": app["answers_used"]}
            app["follow_up_date"] = (date.today() + timedelta(days=7)).isoformat()
            self._transition(app, "submitted", confirmation_type)
        else:
            self._transition(app, "submission_unconfirmed", "no confirmation evidence captured")
        return self._save(app)

    def confirm_unconfirmed(self, app_id: str, confirmation_type: str, evidence: str) -> dict:
        """User later confirms (e.g. found the confirmation email)."""
        app = self._require(app_id)
        if app["status"] != "submission_unconfirmed":
            raise TransitionError("application is not awaiting confirmation")
        if confirmation_type not in CONFIRMATION_TYPES or not (evidence or "").strip():
            raise ApprovalError("confirmation evidence is required")
        return self.record_submission(app_id, app["submission_attempts"][-1]["attempt_id"], confirmation_type, evidence)

    # ---- tracking ------------------------------------------------------
    def update_status(self, app_id: str, status: str, note: str | None = None, follow_up_date: str | None = None,
                      recruiter: dict | None = None) -> dict:
        app = self._require(app_id)
        if status == "submitted":
            raise TransitionError("use record_submission with confirmation evidence to mark submitted")
        if status != app["status"]:
            self._transition(app, status, note)
        elif note:
            app["notes"].append({"at": now_iso(), "note": note})
        if follow_up_date:
            app["follow_up_date"] = date.fromisoformat(follow_up_date).isoformat()
        if recruiter:
            app["recruiter"] = recruiter
        return self._save(app)

    def due_follow_ups(self, today: date | None = None) -> list[dict]:
        today = today or date.today()
        return [a for a in self.all() if a.get("follow_up_date") and a["status"] not in TERMINAL
                and date.fromisoformat(a["follow_up_date"]) <= today]

    def _require(self, app_id: str) -> dict:
        app = self.get(app_id)
        if app is None:
            raise LookupError(f"no application {app_id!r}")
        return app
