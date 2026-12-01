"""Persistent application answer bank (candidate knowledge base).

Flow for any application question: ``lookup`` → reuse a verified answer, otherwise the host
agent asks the candidate → ``record`` (validated) → if sensitive, ``verify`` after explicit
confirmation → available to future application agents.
"""

from __future__ import annotations

import datetime as _dt
import re
from typing import Any

from .storage import Store, new_id, now_iso
from .text import jaccard, norm, tokens

ANSWER_TYPES = ("text", "number", "date", "boolean", "choice", "multi_choice", "salary",
                "work_authorization", "relocation", "availability")

# Categories that must be explicitly confirmed by the candidate before reuse.
SENSITIVE_PATTERNS = {
    "salary": r"salary|compensation|pay|rate|ctc|expected",
    "work_authorization": r"authori[sz]ed|visa|sponsor|right to work|citizenship|work permit",
    "relocation": r"relocat",
    "availability": r"notice period|start date|available|availability",
    "legal": r"convicted|criminal|background check|disability|veteran|gender|race|ethnicity",
}
STOPWORDS = {"what", "is", "your", "are", "you", "the", "a", "an", "do", "of", "to", "in", "for", "please", "and", "or", "have", "will"}


def normalize_question(q: str) -> str:
    return " ".join(t for t in sorted(tokens(q)) if t not in STOPWORDS)


def classify(question: str) -> str | None:
    for cat, pat in SENSITIVE_PATTERNS.items():
        if re.search(pat, question, re.I):
            return cat
    return None


class ValidationError(ValueError):
    pass


def validate_answer(answer: Any, answer_type: str, options: list[str] | None = None) -> Any:
    if answer_type not in ANSWER_TYPES:
        raise ValidationError(f"answer_type must be one of {ANSWER_TYPES}")
    if answer is None or (isinstance(answer, str) and not answer.strip()):
        raise ValidationError("answer is empty")
    if answer_type == "number":
        try:
            return float(answer) if "." in str(answer) else int(answer)
        except ValueError as e:
            raise ValidationError(f"not a number: {answer!r}") from e
    if answer_type == "boolean":
        s = norm(str(answer))
        if s in ("true", "yes", "y", "1"):
            return True
        if s in ("false", "no", "n", "0"):
            return False
        raise ValidationError(f"not a yes/no answer: {answer!r}")
    if answer_type == "date":
        try:
            return _dt.date.fromisoformat(str(answer)).isoformat()
        except ValueError as e:
            raise ValidationError("date must be ISO format YYYY-MM-DD") from e
    if answer_type == "choice":
        if options and answer not in options:
            raise ValidationError(f"{answer!r} is not one of {options}")
        return answer
    if answer_type == "multi_choice":
        vals = answer if isinstance(answer, list) else [a.strip() for a in str(answer).split(",")]
        if options and any(v not in options for v in vals):
            raise ValidationError(f"values must be from {options}")
        return vals
    if answer_type == "salary":
        if not isinstance(answer, dict) or not {"amount", "currency", "period"} <= set(answer):
            raise ValidationError("salary answer must be {amount, currency, period}")
        return answer
    return str(answer).strip() if isinstance(answer, str) else answer


class AnswerBank:
    def __init__(self, store: Store, candidate_id: str):
        self.store, self.candidate_id = store, candidate_id

    def _load(self) -> dict:
        return self.store.read("answer_banks", self.candidate_id, {"candidate_id": self.candidate_id, "answers": []})

    def _save(self, bank: dict) -> None:
        self.store.write("answer_banks", self.candidate_id, bank)

    def all(self) -> list[dict]:
        return self._load()["answers"]

    def lookup(self, question: str, min_similarity: float = 0.6, verified_only: bool = True) -> dict | None:
        """Best stored answer for a question, or None. Sensitive answers are only reused if verified."""
        qn = set(normalize_question(question).split())
        best, best_sim = None, 0.0
        for a in self.all():
            sim = jaccard(qn, set(a["normalized"].split()))
            if sim > best_sim:
                best, best_sim = a, sim
        if not best or best_sim < min_similarity:
            return None
        if (verified_only or best.get("sensitive_category")) and not best["verified"]:
            return None
        return {**best, "similarity": round(best_sim, 3)}

    def record(self, question: str, answer: Any, answer_type: str = "text", *, source: str = "user",
               verified: bool | None = None, options: list[str] | None = None) -> dict:
        value = validate_answer(answer, answer_type, options)
        cat = classify(question)
        if verified is None:
            # plain user answers are verified; sensitive ones require an explicit confirm step
            verified = source == "user" and cat is None
        with self.store.lock(f"answers-{self.candidate_id}"):
            bank = self._load()
            nq = normalize_question(question)
            existing = next((a for a in bank["answers"] if a["normalized"] == nq), None)
            rec = existing or {"id": new_id("ans"), "created_at": now_iso()}
            rec.update({
                "question": question, "normalized": nq, "answer": value, "answer_type": answer_type,
                "options": options, "source": source, "verified": bool(verified),
                "sensitive_category": cat, "last_confirmed": now_iso() if verified else None,
                "updated_at": now_iso(),
            })
            if not existing:
                bank["answers"].append(rec)
            self._save(bank)
        self.store.audit("answer.recorded", candidate_id=self.candidate_id, answer_id=rec["id"],
                         sensitive=cat, verified=rec["verified"])
        return rec

    def verify(self, answer_id: str) -> dict:
        with self.store.lock(f"answers-{self.candidate_id}"):
            bank = self._load()
            rec = self._find(bank, answer_id)
            rec["verified"], rec["last_confirmed"] = True, now_iso()
            self._save(bank)
        self.store.audit("answer.verified", candidate_id=self.candidate_id, answer_id=answer_id)
        return rec

    def edit(self, answer_id: str, answer: Any) -> dict:
        with self.store.lock(f"answers-{self.candidate_id}"):
            bank = self._load()
            rec = self._find(bank, answer_id)
            rec["answer"] = validate_answer(answer, rec["answer_type"], rec.get("options"))
            rec["verified"] = rec.get("sensitive_category") is None
            rec["last_confirmed"] = now_iso() if rec["verified"] else None
            rec["updated_at"] = now_iso()
            self._save(bank)
        self.store.audit("answer.edited", candidate_id=self.candidate_id, answer_id=answer_id)
        return rec

    def delete(self, answer_id: str) -> bool:
        with self.store.lock(f"answers-{self.candidate_id}"):
            bank = self._load()
            before = len(bank["answers"])
            bank["answers"] = [a for a in bank["answers"] if a["id"] != answer_id]
            self._save(bank)
        self.store.audit("answer.deleted", candidate_id=self.candidate_id, answer_id=answer_id)
        return len(bank["answers"]) < before

    def resolve(self, questions: list[str]) -> dict:
        """Split a form's questions into answered (reusable) and missing (ask the candidate)."""
        answered, missing = [], []
        for q in questions:
            hit = self.lookup(q)
            if hit:
                answered.append({"question": q, "answer_id": hit["id"], "answer": hit["answer"], "similarity": hit["similarity"]})
            else:
                missing.append({"question": q, "sensitive_category": classify(q)})
        return {"answered": answered, "missing": missing}

    @staticmethod
    def _find(bank: dict, answer_id: str) -> dict:
        for a in bank["answers"]:
            if a["id"] == answer_id:
                return a
        raise KeyError(answer_id)
