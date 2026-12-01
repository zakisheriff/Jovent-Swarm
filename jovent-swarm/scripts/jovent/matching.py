"""Candidate ↔ job matching: hard filters + configurable weighted scoring with explanations.

The score measures *fit against stated preferences and documented experience*. It is NOT a
probability of being hired, and the output says so. Unknown job data scores neutral (0.5) and is
listed under ``unknowns`` rather than being guessed.
"""

from __future__ import annotations

import re

from . import profile as P
from .salary import normalise
from .text import canonical_skill, jaccard, norm, tokens

NEUTRAL = 0.5
DISCLAIMER = "Match score reflects fit with your profile and preferences, not the probability of being hired."

TZ_NAMES = {"utc": 0, "gmt": 0, "bst": 1, "cet": 1, "cest": 2, "eet": 2, "est": -5, "edt": -4, "cst": -6,
            "cdt": -5, "mst": -7, "mdt": -6, "pst": -8, "pdt": -7, "ist": 5.5, "sgt": 8, "aest": 10, "jst": 9,
            "gst": 4, "pkt": 5, "wat": 1, "eat": 3, "slst": 5.5}
DEGREE_LEVELS = [("phd", r"\b(phd|ph\.d|doctorate)\b"), ("master", r"\b(master'?s?|msc|m\.sc|mba|m\.s\.)\b"),
                 ("bachelor", r"\b(bachelor'?s?|bsc|b\.sc|b\.s\.|ba\b|beng|b\.tech|undergraduate degree)\b"),
                 ("diploma", r"\b(diploma|associate degree|hnd)\b")]
LEVEL_RANK = {"diploma": 1, "bachelor": 2, "master": 3, "phd": 4}


def parse_utc_offset(s: str | None) -> float | None:
    if not s:
        return None
    t = norm(s)
    m = re.search(r"(?:utc|gmt)\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?", t)
    if m:
        v = int(m[2]) + (int(m[3]) / 60 if m[3] else 0)
        return v if m[1] == "+" else -v
    for name, off in TZ_NAMES.items():
        if re.search(rf"\b{name}\b", t):
            return off
    return None


def _degree_level(text: str) -> int:
    best = 0
    for lvl, pat in DEGREE_LEVELS:
        if re.search(pat, text, re.I):
            best = max(best, LEVEL_RANK[lvl])
    return best


def _salary_in_pref(job: dict, prefs: dict) -> dict | None:
    sal, want = job.get("salary"), prefs.get("salary") or {}
    if not sal or sal.get("max") is None or not want.get("currency") or not want.get("period"):
        return None
    hi = normalise(sal["max"], sal.get("currency"), sal.get("period"), to_currency=want["currency"], to_period=want["period"])
    lo = normalise(sal["min"], sal.get("currency"), sal.get("period"), to_currency=want["currency"], to_period=want["period"])
    if hi["value"] is None:
        return None
    return {"min": lo["value"], "max": hi["value"], "approximate": hi["approximate"],
            "currency": want["currency"], "period": want["period"]}


def hard_filters(profile: dict, job: dict) -> tuple[list[dict], list[str]]:
    """Return (failures, unknown_checks). A failure is never hidden by a high weighted score."""
    prefs, enabled = profile["preferences"], profile["matching"]["hard_filters"]
    fails, unknown = [], []
    text = norm(f"{job.get('title')} {job.get('description')}")
    loc = norm(f"{job.get('location')} {job.get('country')}")

    def fail(name, detail):
        fails.append({"filter": name, "detail": detail})

    if enabled.get("min_salary") and (prefs.get("salary") or {}).get("minimum") is not None:
        s = _salary_in_pref(job, prefs)
        if s is None:
            unknown.append("salary not disclosed or not comparable")
        else:
            tolerance = 0.9 if s["approximate"] else 1.0  # FX conversions are approximate
            if s["max"] < prefs["salary"]["minimum"] * tolerance:
                fail("min_salary", f"pays up to ~{s['max']:,.0f} {s['currency']}/{s['period']}, minimum is "
                                   f"{prefs['salary']['minimum']:,.0f}")
    if enabled.get("work_arrangement") and prefs.get("work_arrangements"):
        wa = job.get("work_arrangement")
        if wa is None:
            unknown.append("work arrangement not stated")
        elif wa not in prefs["work_arrangements"]:
            fail("work_arrangement", f"job is {wa}; you accept {', '.join(prefs['work_arrangements'])}")
    if enabled.get("employment_type") and prefs.get("employment_types"):
        et = job.get("employment_type")
        if et is None:
            unknown.append("employment type not stated")
        elif et not in prefs["employment_types"]:
            fail("employment_type", f"job is {et}; you want {', '.join(prefs['employment_types'])}")
    if enabled.get("excluded_countries"):
        for c in prefs.get("excluded_countries", []):
            if norm(c) and re.search(rf"\b{re.escape(norm(c))}\b", loc):
                fail("excluded_countries", f"location '{job.get('location')}' is in excluded country {c}")
    if enabled.get("excluded_companies"):
        for c in prefs.get("excluded_companies", []):
            if norm(c) and norm(c) == norm(job.get("company")):
                fail("excluded_companies", f"{job.get('company')} is excluded")
    if enabled.get("excluded_industries"):
        hay = norm(" ".join(job.get("tags") or []) + " " + (job.get("industry") or ""))
        for ind in prefs.get("excluded_industries", []):
            if norm(ind) and norm(ind) in hay:
                fail("excluded_industries", f"industry '{ind}' is excluded")
    if enabled.get("max_required_years") and prefs.get("max_required_years") is not None:
        req = job.get("experience_years_min")
        if req is None:
            unknown.append("required experience not stated")
        elif req > prefs["max_required_years"]:
            fail("max_required_years", f"requires {req}+ years; your limit is {prefs['max_required_years']}")
    if enabled.get("work_authorization"):
        auth = prefs.get("work_authorization") or {}
        countries = [norm(c) for c in auth.get("authorized_countries", [])]
        restricted = re.search(r"\b(\w[\w .]{1,20}?)\s+only\b", loc)
        if restricted and countries and not any(c in restricted.group(1) for c in countries):
            fail("work_authorization", f"listing restricted to '{restricted.group(0)}'")
        if auth.get("requires_sponsorship") and re.search(
                r"(no|not|unable to|cannot|can't)\s+(provide\s+|offer\s+)?(visa\s+)?sponsor", text):
            fail("work_authorization", "employer states it does not sponsor visas")
    if enabled.get("exclude_keywords"):
        for kw in prefs.get("exclude_keywords", []):
            if norm(kw) and re.search(rf"\b{re.escape(norm(kw))}\b", text):
                fail("exclude_keywords", f"mentions excluded keyword '{kw}'")
    return fails, unknown


def score_job(profile: dict, job: dict, weights: dict | None = None) -> dict:
    weights = weights or profile["matching"]["weights"]
    if abs(sum(weights.values()) - 100) > 0.01:
        raise ValueError("weights must sum to 100")
    prefs = profile["preferences"]
    cand_skills = {canonical_skill(s) for s in P.get(profile, "professional.technical_skills", default=[])}
    years = P.get(profile, "professional.years_experience")
    comps, reasons, concerns, unknowns = {}, [], [], []

    # skills
    req = [canonical_skill(s) for s in job.get("required_skills") or []]
    pref = [canonical_skill(s) for s in job.get("preferred_skills") or []]
    matched = [s for s in req if s in cand_skills]
    missing = [s for s in req if s not in cand_skills]
    matched_pref = [s for s in pref if s in cand_skills]
    if req:
        comps["skills"] = 0.8 * len(matched) / len(req) + 0.2 * (len(matched_pref) / len(pref) if pref else len(matched) / len(req))
        if matched:
            reasons.append(f"You have {len(matched)}/{len(req)} required skills: {', '.join(matched[:8])}")
        if missing:
            concerns.append(f"Missing required skills: {', '.join(missing[:8])}")
    else:
        comps["skills"] = NEUTRAL
        unknowns.append("required skills not identifiable")

    # experience
    jmin, jmax = job.get("experience_years_min"), job.get("experience_years_max")
    if years is None or jmin is None:
        comps["experience"] = NEUTRAL
        unknowns.append("experience requirement or your years of experience unknown")
    elif years >= jmin:
        comps["experience"] = 0.75 if (jmax is not None and years > jmax + 3) else 1.0
        reasons.append(f"Your ~{years} years meets the {jmin}+ year requirement")
        if comps["experience"] < 1:
            concerns.append("You may be over-qualified for this level")
    else:
        comps["experience"] = max(0.0, 1 - (jmin - years) / max(jmin, 1))
        concerns.append(f"Asks for {jmin}+ years; you have ~{years}")

    # responsibilities / role fit
    titles = prefs.get("target_titles") or []
    title_sim = max((jaccard(tokens(t), tokens(job.get("title") or "")) for t in titles), default=None)
    all_job_skills = set(req) | set(pref)
    skill_overlap = len(all_job_skills & cand_skills) / len(all_job_skills) if all_job_skills else None
    parts = [(0.6, title_sim), (0.4, skill_overlap)]
    known = [(w, v) for w, v in parts if v is not None]
    comps["responsibilities"] = sum(w * v for w, v in known) / sum(w for w, _ in known) if known else NEUTRAL
    if title_sim is not None and title_sim >= 0.5:
        reasons.append(f"Title aligns with your target roles ({job.get('title')})")

    # salary
    s = _salary_in_pref(job, prefs)
    want = prefs.get("salary") or {}
    if s is None:
        comps["salary"] = NEUTRAL
        if job.get("salary") is None:
            concerns.append("Salary not disclosed")
            unknowns.append("salary")
        elif want.get("minimum") is not None:
            unknowns.append("salary currency/period could not be compared")
    elif want.get("minimum") is None:
        comps["salary"] = NEUTRAL
    else:
        mn, pf = want["minimum"], want.get("preferred") or want["minimum"]
        if s["max"] >= pf:
            comps["salary"] = 1.0
        elif s["max"] >= mn:
            comps["salary"] = 0.7 + 0.3 * ((s["max"] - mn) / (pf - mn) if pf > mn else 1)
        else:
            comps["salary"] = max(0.0, 0.5 * s["max"] / mn)
        tag = " (approx. FX)" if s["approximate"] else ""
        rng = f"{s['min']:,.0f}–{s['max']:,.0f} {s['currency']}/{s['period']}{tag}"
        (reasons if comps["salary"] >= 0.7 else concerns).append(f"Pays {rng} vs your minimum {mn:,.0f}")

    # hours & timezone
    cand_off = parse_utc_offset(prefs.get("timezone"))
    job_off = parse_utc_offset(job.get("timezone") or job.get("working_hours") or "")
    max_off = prefs.get("max_timezone_offset_hours")
    if cand_off is not None and job_off is not None:
        diff = abs(cand_off - job_off)
        diff = min(diff, 24 - diff)
        limit = max_off if max_off is not None else 4
        comps["hours_timezone"] = 1.0 if diff <= limit else max(0.0, 1 - (diff - limit) / 8)
        (reasons if diff <= limit else concerns).append(f"Time-zone difference ~{diff:g}h")
    else:
        comps["hours_timezone"] = NEUTRAL
        unknowns.append("working hours / time zone")
    wh = norm(job.get("working_hours"))
    flex_req = (prefs.get("working_hours") or {}).get("flexible_required")
    if flex_req and wh:
        if "flexible" in wh or "async" in wh:
            comps["hours_timezone"] = min(1.0, comps["hours_timezone"] + 0.3)
        else:
            concerns.append("Hours may not be flexible")

    # location
    wa = job.get("work_arrangement")
    if prefs.get("work_arrangements") and wa:
        loc_score = 1.0 if wa in prefs["work_arrangements"] else 0.1
    else:
        loc_score = NEUTRAL
    countries = [norm(c) for c in prefs.get("preferred_countries") or []]
    loc = norm(f"{job.get('location')} {job.get('country')}")
    if countries and loc.strip() and wa != "remote":
        loc_score = (loc_score + (1.0 if any(c in loc for c in countries) else 0.2)) / 2
    comps["location"] = loc_score

    # education
    edu_req = job.get("education") or ""
    req_level = _degree_level(f"{edu_req} {job.get('description') or ''}" if not edu_req else edu_req)
    cand_level = _degree_level(" ".join(P.get(profile, "professional.education", default=[])))
    if req_level == 0:
        comps["education"] = NEUTRAL if not edu_req else 1.0
    elif cand_level >= req_level:
        comps["education"] = 1.0
    elif cand_level == 0:
        comps["education"] = NEUTRAL
        unknowns.append("your education level could not be confirmed")
    else:
        comps["education"] = 0.4
        concerns.append("Education requirement may be higher than your qualification")

    overall = sum(weights[k] * comps[k] for k in weights) / 100
    failures, filter_unknowns = hard_filters(profile, job)
    return {
        "job_id": job.get("job_id"),
        "overall": round(overall * 100, 1),
        "components": {k: round(v * 100, 1) for k, v in comps.items()},
        "weights": weights,
        "passes_hard_filters": not failures,
        "hard_filter_failures": failures,
        "matched_skills": matched, "missing_skills": missing,
        "reasons_match": reasons, "concerns": concerns,
        "unknowns": sorted(set(unknowns + filter_unknowns)),
        "verification_status": (job.get("verification") or {}).get("status", "unverified"),
        "disclaimer": DISCLAIMER,
    }


def rank(profile: dict, jobs: list[dict], top: int | None = None, include_failed: bool = True) -> list[dict]:
    """Eligible jobs first (by score), then hard-filter failures, suspicious/expired last."""
    scored = []
    for j in jobs:
        s = score_job(profile, j)
        status = s["verification_status"]
        bucket = 0 if s["passes_hard_filters"] and status not in ("suspicious", "expired") else (1 if status not in ("suspicious", "expired") else 2)
        if not include_failed and bucket:
            continue
        scored.append((bucket, -s["overall"], s, j))
    scored.sort(key=lambda x: (x[0], x[1]))
    out = [{**s, "title": j.get("title"), "company": j.get("company"), "url": j.get("url")} for _, _, s, j in scored]
    return out[:top] if top else out
