"""Candidate profile: schema, provenance tracking, validation and least-privilege views.

Every leaf value is a *field*: ``{"value", "provenance", "confidence", "updated_at"}``.
Provenance levels (strongest first):

* ``verified``     — confirmed by the candidate.
* ``user_provided``— typed by the candidate but not re-confirmed.
* ``ai_extracted`` — parsed from the resume; must be confirmed before use in applications.
* ``inferred``     — guessed; NEVER used as a fact in any document or application.
"""

from __future__ import annotations

import copy
from typing import Any

from .storage import Store, new_id, now_iso
from .text import canonical_skill

PROVENANCE = ("verified", "user_provided", "ai_extracted", "inferred")
FACT_PROVENANCE = {"verified", "user_provided"}
SCHEMA_VERSION = 1

WORK_ARRANGEMENTS = ("remote", "hybrid", "onsite")
EMPLOYMENT_TYPES = ("full_time", "part_time", "contract", "internship", "temporary", "freelance")
SALARY_PERIODS = ("hour", "day", "week", "month", "year")

DEFAULT_WEIGHTS = {
    "skills": 30, "experience": 20, "responsibilities": 15, "salary": 15,
    "hours_timezone": 10, "location": 5, "education": 5,
}

LIST_FIELDS = {
    "professional": ["experience", "education", "projects", "technical_skills", "soft_skills",
                     "certifications", "achievements", "languages", "internships"],
}


def field(value: Any, provenance: str = "user_provided", confidence: float = 1.0) -> dict:
    if provenance not in PROVENANCE:
        raise ValueError(f"provenance must be one of {PROVENANCE}")
    return {"value": value, "provenance": provenance, "confidence": confidence, "updated_at": now_iso()}


def new_profile(candidate_id: str | None = None) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "candidate_id": candidate_id or new_id("cand"),
        "created_at": now_iso(),
        "updated_at": now_iso(),
        "source_documents": [],
        "personal": {k: None for k in ("full_name", "email", "phone", "country", "location", "linkedin",
                                       "github", "portfolio", "website")},
        "professional": {
            "summary": None, "years_experience": None,
            **{k: [] for k in LIST_FIELDS["professional"]},
        },
        "preferences": {
            "target_titles": [], "target_industries": [], "excluded_industries": [],
            "preferred_countries": [], "excluded_countries": [], "excluded_companies": [],
            "work_arrangements": [], "employment_types": [],
            "salary": {"minimum": None, "preferred": None, "currency": None, "period": None},
            "working_hours": {"preferred": None, "max_hours_per_week": None, "flexible_required": None},
            "timezone": None, "max_timezone_offset_hours": None,
            "seniority_levels": [], "max_required_years": None,
            "relocation": None,
            "work_authorization": {"authorized_countries": [], "requires_sponsorship": None},
            "exclude_keywords": [],
        },
        "matching": {"weights": dict(DEFAULT_WEIGHTS), "hard_filters": {
            "min_salary": True, "work_arrangement": True, "employment_type": True,
            "excluded_countries": True, "excluded_industries": True, "excluded_companies": True,
            "max_required_years": True, "work_authorization": True, "exclude_keywords": True,
        }},
    }


def from_extraction(extraction: dict, candidate_id: str | None = None) -> dict:
    p = new_profile(candidate_id)
    for k, v in (extraction.get("personal") or {}).items():
        if v:
            p["personal"][k] = {**v, "updated_at": now_iso()}
    for k, v in (extraction.get("professional") or {}).items():
        if isinstance(v, list):
            p["professional"][k] = [{**x, "updated_at": now_iso()} for x in v]
        elif v:
            p["professional"][k] = {**v, "updated_at": now_iso()}
    if extraction.get("source_file"):
        p["source_documents"].append({"path": extraction["source_file"], "added_at": now_iso(), "role": "original_resume"})
    return p


# ------------------------------------------------------------------ access helpers

def _walk(profile: dict, path: str) -> tuple[Any, str]:
    parts = path.split(".")
    node = profile
    for part in parts[:-1]:
        node = node[part]
    return node, parts[-1]


def get(profile: dict, path: str, *, facts_only: bool = False, default: Any = None) -> Any:
    """Return the raw value at ``path`` (unwrapping fields). Lists return values only.

    With ``facts_only`` only verified/user_provided values are returned. ``inferred`` values are
    never returned by this function.
    """
    try:
        node, key = _walk(profile, path)
        v = node[key]
    except (KeyError, TypeError):
        return default
    allowed = FACT_PROVENANCE if facts_only else {"verified", "user_provided", "ai_extracted"}

    def unwrap(x):
        if isinstance(x, dict) and "provenance" in x and "value" in x:
            return x["value"] if x["provenance"] in allowed else None
        return x

    if isinstance(v, list):
        return [u for u in (unwrap(x) for x in v) if u not in (None, "")]
    out = unwrap(v)
    return default if out is None else out


def set_value(profile: dict, path: str, value: Any, provenance: str = "user_provided") -> dict:
    node, key = _walk(profile, path)
    if path.startswith(("preferences.", "matching.")):
        node[key] = value  # preferences are the candidate's own statements; stored raw
    elif isinstance(node.get(key), list) or (path.split(".")[0] == "professional" and key in LIST_FIELDS["professional"]):
        values = value if isinstance(value, list) else [value]
        if key == "technical_skills":
            values = [canonical_skill(v) for v in values]
        node[key] = [field(v, provenance) for v in values]
    else:
        node[key] = field(value, provenance)
    profile["updated_at"] = now_iso()
    return profile


def confirm(profile: dict, path: str) -> int:
    """Promote ai_extracted / user_provided values at ``path`` to verified. Returns count."""
    node, key = _walk(profile, path)
    v = node.get(key)
    items = v if isinstance(v, list) else [v]
    n = 0
    for x in items:
        if isinstance(x, dict) and x.get("provenance") in ("ai_extracted", "user_provided"):
            x["provenance"], x["updated_at"] = "verified", now_iso()
            n += 1
    profile["updated_at"] = now_iso()
    return n


def pending_confirmations(profile: dict) -> list[str]:
    out = []
    for section in ("personal", "professional"):
        for k, v in profile[section].items():
            items = v if isinstance(v, list) else [v]
            if any(isinstance(x, dict) and x.get("provenance") in ("ai_extracted", "inferred") for x in items):
                out.append(f"{section}.{k}")
    return out


def validate(profile: dict) -> dict:
    errors, warnings = [], []
    if profile.get("schema_version") != SCHEMA_VERSION:
        errors.append("unsupported schema_version")
    for section in ("personal", "professional"):
        for k, v in profile.get(section, {}).items():
            for x in (v if isinstance(v, list) else [v]):
                if x is not None and (not isinstance(x, dict) or x.get("provenance") not in PROVENANCE):
                    errors.append(f"{section}.{k}: malformed field")
    prefs = profile.get("preferences", {})
    bad = [a for a in prefs.get("work_arrangements", []) if a not in WORK_ARRANGEMENTS]
    if bad:
        errors.append(f"preferences.work_arrangements: invalid {bad}")
    bad = [a for a in prefs.get("employment_types", []) if a not in EMPLOYMENT_TYPES]
    if bad:
        errors.append(f"preferences.employment_types: invalid {bad}")
    sal = prefs.get("salary", {})
    if sal.get("minimum") is not None:
        if not sal.get("currency") or sal.get("period") not in SALARY_PERIODS:
            errors.append("preferences.salary: minimum requires currency and period")
        if sal.get("preferred") is not None and sal["preferred"] < sal["minimum"]:
            warnings.append("preferences.salary: preferred is below minimum")
    w = profile.get("matching", {}).get("weights", {})
    if w and abs(sum(w.values()) - 100) > 0.01:
        errors.append(f"matching.weights must sum to 100 (got {sum(w.values())})")
    if not get(profile, "personal.email"):
        warnings.append("personal.email missing (needed for applications)")
    if not prefs.get("target_titles"):
        warnings.append("preferences.target_titles empty — discovery will rely on resume skills")
    pend = pending_confirmations(profile)
    if pend:
        warnings.append(f"{len(pend)} field groups still need candidate confirmation: {', '.join(pend)}")
    return {"valid": not errors, "errors": errors, "warnings": warnings}


# ------------------------------------------------------------------ least-privilege views

ROLE_VIEWS = {
    # discovery workers never see identity or contact details
    "job-discovery": ["preferences.target_titles", "preferences.target_industries", "preferences.preferred_countries",
                      "preferences.work_arrangements", "preferences.employment_types", "professional.technical_skills",
                      "professional.years_experience", "preferences.exclude_keywords"],
    "company-research": ["preferences.target_industries"],
    "salary-intelligence": ["preferences.salary", "preferences.preferred_countries"],
    "candidate-matching": ["professional.technical_skills", "professional.years_experience", "professional.summary",
                           "professional.experience", "professional.projects", "professional.education",
                           "professional.certifications", "preferences"],
    "job-verification": [],
    "resume-tailoring": ["personal", "professional"],
    "cover-letter": ["personal.full_name", "professional"],
    "application-assistant": ["personal", "professional", "preferences.salary", "preferences.relocation",
                              "preferences.work_authorization"],
    "quality-reviewer": ["professional"],
}


def view_for(profile: dict, role: str) -> dict:
    """Minimal profile slice for an agent role. Only non-inferred values; identity only where needed."""
    if role not in ROLE_VIEWS:
        raise KeyError(f"unknown role {role!r}; known: {sorted(ROLE_VIEWS)}")
    out: dict = {"candidate_id": profile["candidate_id"]}
    for path in ROLE_VIEWS[role]:
        node, key = _walk(profile, path)
        val = node.get(key)
        if isinstance(val, dict) and not ("provenance" in val):
            # a whole section / preference object
            if path.split(".")[0] in ("personal", "professional"):
                val = {k: get(profile, f"{path}.{k}") for k in val}
            else:
                val = copy.deepcopy(val)
        else:
            val = get(profile, path)
        out[path] = val
    return out


def save(store: Store, profile: dict) -> None:
    store.write("profiles", profile["candidate_id"], profile)
    store.audit("profile.saved", candidate_id=profile["candidate_id"])


def load(store: Store, candidate_id: str | None = None) -> dict:
    ids = store.list("profiles")
    if candidate_id is None:
        if len(ids) != 1:
            raise LookupError(f"specify --candidate (profiles: {ids or 'none'})")
        candidate_id = ids[0]
    p = store.read("profiles", candidate_id)
    if p is None:
        raise LookupError(f"no profile {candidate_id!r}")
    return p
