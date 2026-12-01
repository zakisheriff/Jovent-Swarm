"""Application documents: fact packs, ATS-friendly tailored resumes and a fabrication checker.

LLM agents write the prose (cover letters, answers). This module provides the *only* facts they
may use (``fact_pack``) and an independent checker (``check_claims``) the quality reviewer runs
on everything before it can be approved. Original resumes are never modified — tailored
versions are written as new files.
"""

from __future__ import annotations

import re
from pathlib import Path

from . import profile as P
from .storage import Store, now_iso, stable_hash
from .text import SKILL_ALIASES, canonical_skill, extract_skills, norm, tokens


def fact_pack(profile: dict, job: dict | None = None, include_unconfirmed: bool = False) -> dict:
    """Candidate facts allowed in documents. Only verified/user-provided values unless the caller
    explicitly includes unconfirmed (ai_extracted) values, which are then labelled."""
    facts_only = not include_unconfirmed
    g = lambda path: P.get(profile, path, facts_only=facts_only)
    pack = {
        "candidate_id": profile["candidate_id"],
        "name": g("personal.full_name"), "email": g("personal.email"), "phone": g("personal.phone"),
        "location": g("personal.location"), "linkedin": g("personal.linkedin"), "github": g("personal.github"),
        "portfolio": g("personal.portfolio") or g("personal.website"),
        "summary": g("professional.summary"), "years_experience": g("professional.years_experience"),
        "skills": g("professional.technical_skills") or [], "soft_skills": g("professional.soft_skills") or [],
        "experience": g("professional.experience") or [], "internships": g("professional.internships") or [],
        "projects": g("professional.projects") or [], "education": g("professional.education") or [],
        "certifications": g("professional.certifications") or [], "achievements": g("professional.achievements") or [],
        "languages": g("professional.languages") or [],
        "includes_unconfirmed": include_unconfirmed,
    }
    if job:
        job_sk = {canonical_skill(s) for s in (job.get("required_skills") or []) + (job.get("preferred_skills") or [])}
        pack["relevant_skills"] = [s for s in pack["skills"] if canonical_skill(s) in job_sk]
        pack["job"] = {"title": job.get("title"), "company": job.get("company"),
                       "required_skills": job.get("required_skills"), "preferred_skills": job.get("preferred_skills")}
    return pack


def _relevance(entry: str, keywords: set[str]) -> int:
    return len(tokens(entry) & keywords) + 3 * len(set(extract_skills(entry)) & keywords)


def tailor_resume(profile: dict, job: dict, include_unconfirmed: bool = False) -> str:
    """ATS-friendly Markdown resume: same facts, reordered and emphasised for this job."""
    f = fact_pack(profile, job, include_unconfirmed)
    kw = {canonical_skill(s) for s in (job.get("required_skills") or []) + (job.get("preferred_skills") or [])}
    kw |= tokens(job.get("title") or "")
    skills = sorted(f["skills"], key=lambda s: (canonical_skill(s) not in kw, f["skills"].index(s)))
    lines = [f"# {f['name'] or '[Name — confirm in profile]'}"]
    contact = " | ".join(x for x in [f["email"], f["phone"], f["location"], f["linkedin"], f["github"], f["portfolio"]] if x)
    if contact:
        lines.append(contact)
    if f["summary"]:
        lines += ["", "## Summary", f["summary"]]
    if skills:
        lines += ["", "## Skills", ", ".join(skills)]
    for title, key in [("Experience", "experience"), ("Internships", "internships"), ("Projects", "projects")]:
        items = sorted(f[key], key=lambda e: -_relevance(e, kw))
        if items:
            lines += ["", f"## {title}"] + [f"- {e}" if "\n" not in e else e for e in items]
    for title, key in [("Education", "education"), ("Certifications", "certifications"),
                       ("Achievements", "achievements"), ("Languages", "languages")]:
        if f[key]:
            lines += ["", f"## {title}"] + [f"- {e}" for e in f[key]]
    return "\n".join(lines).strip() + "\n"


_ALL_SKILL_TERMS = set(SKILL_ALIASES) | {a for al in SKILL_ALIASES.values() for a in al}
CLAIM_PATTERNS = [
    (r"\b(\d+)\+?\s*(years|yrs)\b", "years claim"),
    (r"\b\d+(\.\d+)?\s*%", "percentage"),
    (r"\b(led|managed|supervised)\s+(a\s+)?team\s+of\s+\d+", "team size"),
    (r"\$\s?\d[\d,.]*\s*[kKmM]?", "money figure"),
]


def check_claims(document: str, profile: dict, job: dict | None = None, include_unconfirmed: bool = False) -> dict:
    """Flag statements in a generated document that are not supported by candidate facts.

    Checks: skills claimed but absent from the profile; numeric claims (years, %, team sizes,
    money) that do not appear in any source fact; placeholders left in the text.
    """
    f = fact_pack(profile, None, include_unconfirmed)
    source = "\n".join(str(v) for k, v in f.items() if k not in ("candidate_id",) and v)
    source_norm = norm(source)
    cand_skills = {canonical_skill(s) for s in f["skills"]}
    job_text = norm(f"{(job or {}).get('description') or ''} {(job or {}).get('title') or ''}")
    issues = []

    for sk in extract_skills(document):
        if sk not in cand_skills and sk not in norm(source):
            issues.append({"type": "unsupported_skill", "claim": sk,
                           "detail": "skill not in candidate profile" + (" (it appears in the job ad — do not claim it)" if sk in job_text else "")})
    for pat, label in CLAIM_PATTERNS:
        for m in re.finditer(pat, document, re.I):
            claim = m.group(0)
            if norm(claim) not in source_norm and not _number_supported(claim, source):
                issues.append({"type": "unsupported_number", "claim": claim, "detail": label})
    yrs = f.get("years_experience")
    for m in re.finditer(r"\b(\d+)\+?\s*(years|yrs)\b(?:\s+of)?\s+(?:professional\s+|industry\s+)?experience", document, re.I):
        if yrs is not None and int(m.group(1)) > float(yrs) + 0.5:
            issues.append({"type": "inflated_experience", "claim": m.group(0), "detail": f"profile says ~{yrs} years"})
    for m in re.finditer(r"\[[A-Z][^\]]{0,40}\]|\{\{.*?\}\}|lorem ipsum|TODO|XXX", document):
        issues.append({"type": "placeholder", "claim": m.group(0), "detail": "unfilled placeholder"})
    for phrase in ("i am writing to express my interest", "to whom it may concern", "i believe i would be a great fit",
                   "dynamic team", "fast-paced environment", "passionate about leveraging", "synergy"):
        if phrase in norm(document):
            issues.append({"type": "generic_phrase", "claim": phrase, "detail": "generic / AI-sounding phrasing"})
    blocking = [i for i in issues if i["type"] in ("unsupported_skill", "unsupported_number", "inflated_experience", "placeholder")]
    return {"passed": not blocking, "issues": issues, "blocking": len(blocking), "checked_at": now_iso()}


def _number_supported(claim: str, source: str) -> bool:
    nums = re.findall(r"\d+(?:\.\d+)?", claim)
    return bool(nums) and all(re.search(rf"(?<![\d.]){re.escape(n)}(?![\d])", source) for n in nums)


def save_document(store: Store, candidate_id: str, job_id: str, kind: str, content: str, ext: str = "md") -> Path:
    """Write a new versioned document; never overwrites originals."""
    d = store.home / "documents" / candidate_id / job_id
    d.mkdir(parents=True, exist_ok=True)
    version = stable_hash(content, 10)
    p = d / f"{kind}-{version}.{ext}"
    p.write_text(content, encoding="utf-8")
    p.chmod(0o600)
    store.audit("document.saved", candidate_id=candidate_id, job_id=job_id, kind=kind, version=version)
    return p
