"""Job records: normalisation, field extraction from descriptions, persistence and deduplication.

Missing information is always ``None`` (never invented). Everything parsed from a description
is marked in ``record["derived_fields"]`` so reviewers can see what came from heuristics.
"""

from __future__ import annotations

import html
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from .salary import parse_salary
from .storage import Store, now_iso, stable_hash
from .text import extract_skills, jaccard, norm, shingles

VERIFICATION_STATUSES = ("verified", "partially_verified", "unverified", "expired", "suspicious")

JOB_FIELDS = [
    "title", "company", "url", "apply_url", "description", "location", "country", "work_arrangement",
    "employment_type", "salary", "required_skills", "preferred_skills", "experience_years_min",
    "experience_years_max", "seniority", "education", "working_hours", "timezone", "date_posted",
    "deadline", "application_method", "source", "source_id",
]

TRACKING_PARAMS = re.compile(r"^(utm_|ref$|refid|source$|src$|trk|gh_src|lever-source|fbclid|gclid|mc_)", re.I)


def canonical_url(url: str | None) -> str | None:
    if not url:
        return None
    parts = urlsplit(url.strip())
    q = [(k, v) for k, v in parse_qsl(parts.query) if not TRACKING_PARAMS.match(k)]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower() or "https", parts.netloc.lower().removeprefix("www."), path, urlencode(sorted(q)), ""))


def strip_html(s: str | None) -> str:
    if not s:
        return ""
    s = re.sub(r"<(br|/p|/li|/h\d|/div)\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<li[^>]*>", "\n- ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = html.unescape(s)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", s)).strip()


def detect_arrangement(text: str) -> str | None:
    t = text.lower()
    if re.search(r"\bhybrid\b", t):
        return "hybrid"
    if re.search(r"\b(fully remote|100% remote|remote[- ]first|work from home|wfh|remote)\b", t):
        if re.search(r"\b(not remote|no remote|on-?site only)\b", t):
            return "onsite"
        return "remote"
    if re.search(r"\b(on-?site|in[- ]office|in person)\b", t):
        return "onsite"
    return None


def detect_employment_type(text: str) -> str | None:
    t = text.lower()
    for key, pat in [("internship", r"\bintern(ship)?\b"), ("part_time", r"\bpart[- ]time\b"),
                     ("contract", r"\b(contract(or)?|fixed[- ]term|b2b)\b"), ("freelance", r"\bfreelance\b"),
                     ("temporary", r"\btemporary\b"), ("full_time", r"\bfull[- ]time\b|\bpermanent\b")]:
        if re.search(pat, t):
            return key
    return None


def detect_experience(text: str) -> tuple[int | None, int | None]:
    t = text.lower()
    m = re.search(r"(\d{1,2})\s*(?:-|–|to)\s*(\d{1,2})\+?\s*(?:years|yrs)", t)
    if m:
        return int(m[1]), int(m[2])
    m = re.search(r"(?:at least|minimum(?: of)?|min\.?)?\s*(\d{1,2})\+?\s*(?:years|yrs)(?:'|’)?\s*(?:of\s+)?(?:\w+\s+){0,4}?(?:experience|exp\b)", t)
    if m:
        return int(m[1]), None
    if re.search(r"\b(no experience required|entry[- ]level|graduate|fresher)\b", t):
        return 0, 1
    return None, None


def detect_seniority(title: str, text: str = "") -> str | None:
    t = f"{title} {text[:300]}".lower()
    for level, pat in [("intern", r"\bintern"), ("principal", r"\b(principal|staff|distinguished)\b"),
                       ("lead", r"\b(lead|head of|manager|director)\b"), ("senior", r"\b(senior|sr\.?)\b"),
                       ("junior", r"\b(junior|jr\.?|entry[- ]level|graduate|associate)\b"), ("mid", r"\b(mid[- ]level|intermediate)\b")]:
        if re.search(pat, t):
            return level
    return None


def split_required_preferred(desc: str) -> tuple[list[str], list[str]]:
    m = re.search(r"(nice[- ]to[- ]have|preferred|bonus|plus(?:es)?:|desirable|good to have)", desc, re.I)
    if not m:
        return extract_skills(desc), []
    req = extract_skills(desc[:m.start()])
    pref = [s for s in extract_skills(desc[m.start():]) if s not in req]
    return req, pref


def normalize_job(raw: dict, source: str | None = None) -> dict:
    """Build a canonical job record from any adapter / agent output."""
    desc = strip_html(raw.get("description"))
    title = (raw.get("title") or "").strip() or None
    company = (raw.get("company") or "").strip() or None
    blob = f"{title or ''}\n{raw.get('location') or ''}\n{raw.get('job_type') or ''}\n{desc}"
    derived = []

    def take(key, fn):
        if raw.get(key) not in (None, "", []):
            return raw[key]
        v = fn()
        if v not in (None, [], ""):
            derived.append(key)
        return v

    salary = raw.get("salary")
    if isinstance(salary, str) or salary is None:
        salary = parse_salary(salary) if salary else None
        if salary is None:
            m = re.search(r"([$€£₹]\s?\d[\d,.]*\s?[kK]?\s*(?:-|–|to)\s*[$€£₹]?\s?\d[\d,.]*\s?[kK]?[^\n.]{0,25})", desc)
            if m:
                salary = parse_salary(m.group(1))
                if salary:
                    derived.append("salary")

    req, pref = split_required_preferred(desc) if desc else ([], [])
    exp_min, exp_max = detect_experience(desc) if desc else (None, None)
    rec = {
        "title": title, "company": company,
        "url": raw.get("url"), "apply_url": raw.get("apply_url") or raw.get("url"),
        "description": desc or None,
        "location": raw.get("location") or None, "country": raw.get("country") or None,
        "work_arrangement": take("work_arrangement", lambda: detect_arrangement(blob)),
        "employment_type": take("employment_type", lambda: detect_employment_type(blob)),
        "salary": salary,
        "required_skills": take("required_skills", lambda: req),
        "preferred_skills": take("preferred_skills", lambda: pref),
        "experience_years_min": take("experience_years_min", lambda: exp_min),
        "experience_years_max": take("experience_years_max", lambda: exp_max),
        "seniority": take("seniority", lambda: detect_seniority(title or "", desc)),
        "education": raw.get("education"), "working_hours": raw.get("working_hours"),
        "timezone": raw.get("timezone"), "date_posted": raw.get("date_posted"),
        "deadline": raw.get("deadline"), "application_method": raw.get("application_method") or ("external_url" if raw.get("url") else None),
        "source": source or raw.get("source"), "source_id": raw.get("source_id"),
        "tags": raw.get("tags") or [],
    }
    rec["canonical_url"] = canonical_url(rec["url"])
    rec["fingerprint"] = fingerprint(rec)
    rec["job_id"] = "job_" + stable_hash(rec["canonical_url"] or rec["fingerprint"], 14)
    rec["content_hash"] = content_hash(rec)
    rec["derived_fields"] = derived
    rec["verification"] = raw.get("verification") or {"status": "unverified", "checks": [], "flags": []}
    rec["sources_seen"] = [{"source": rec["source"], "url": rec["url"]}]
    rec["status"] = "discovered"
    rec["discovered_at"] = raw.get("discovered_at") or now_iso()
    rec["last_checked"] = raw.get("last_checked")
    return rec


def _company_key(c: str | None) -> str:
    c = norm(c)
    c = re.sub(r"\b(inc|llc|ltd|limited|gmbh|corp|corporation|co|plc|pvt|private|technologies|technology|labs)\b\.?", "", c)
    return re.sub(r"[^a-z0-9]", "", c)


def _title_key(t: str | None) -> str:
    t = norm(t)
    t = re.sub(r"\(.*?\)|\[.*?\]", "", t)
    t = re.sub(r"\b(sr)\b\.?", "senior", t)
    t = re.sub(r"\b(jr)\b\.?", "junior", t)
    t = re.sub(r"\b(remote|hybrid|onsite|m/f/d|f/m/d|w/m/d|all genders)\b", "", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def fingerprint(job: dict) -> str:
    return stable_hash([_company_key(job.get("company")), _title_key(job.get("title"))], 16)


def content_hash(job: dict) -> str:
    """Hash of the material application details. Approval is bound to this value."""
    keys = ["title", "company", "apply_url", "description", "salary", "location", "work_arrangement", "employment_type", "deadline"]
    return stable_hash({k: job.get(k) for k in keys}, 20)


def is_duplicate(a: dict, b: dict, desc_threshold: float = 0.6) -> tuple[bool, str]:
    if a.get("canonical_url") and a.get("canonical_url") == b.get("canonical_url"):
        return True, "same canonical url"
    if a.get("source") and a.get("source") == b.get("source") and a.get("source_id") and a.get("source_id") == b.get("source_id"):
        return True, "same source id"
    same_company = _company_key(a.get("company")) == _company_key(b.get("company")) and _company_key(a.get("company"))
    if not same_company:
        return False, ""
    ta, tb = _title_key(a.get("title")), _title_key(b.get("title"))
    if ta == tb:
        la, lb = norm(a.get("location")), norm(b.get("location"))
        if not la or not lb or la == lb or "remote" in (la + lb):
            return True, "same company + title"
    if jaccard(ta.split(), tb.split()) >= 0.6 and a.get("description") and b.get("description"):
        sim = jaccard(shingles(a["description"]), shingles(b["description"]))
        if sim >= desc_threshold:
            return True, f"same company, similar title, description similarity {sim:.2f}"
    return False, ""


_RANK = {"verified": 4, "partially_verified": 3, "unverified": 2, "expired": 1, "suspicious": 0}


def _merge(keep: dict, other: dict) -> dict:
    """Merge a duplicate into the kept record: fill missing fields, union sources."""
    for k in JOB_FIELDS:
        if keep.get(k) in (None, "", []) and other.get(k) not in (None, "", []):
            keep[k] = other[k]
    seen = {(s["source"], s["url"]) for s in keep["sources_seen"]}
    for s in other.get("sources_seen", []):
        if (s["source"], s["url"]) not in seen:
            keep["sources_seen"].append(s)
    keep["content_hash"] = content_hash(keep)
    return keep


def _prefer(a: dict, b: dict) -> bool:
    """True if a should be kept over b (official career pages and verified records win)."""
    def score(j):
        official = 1 if (j.get("source") or "").startswith(("greenhouse", "lever", "ashby", "company")) else 0
        return (_RANK.get(j["verification"]["status"], 2), official, len(j.get("description") or ""))
    return score(a) >= score(b)


def deduplicate(jobs: list[dict]) -> tuple[list[dict], list[dict]]:
    """Returns (unique_jobs, duplicate_log)."""
    unique: list[dict] = []
    log = []
    for job in jobs:
        for i, kept in enumerate(unique):
            dup, why = is_duplicate(kept, job)
            if dup:
                if _prefer(kept, job):
                    unique[i] = _merge(kept, job)
                    log.append({"kept": kept["job_id"], "dropped": job["job_id"], "reason": why})
                else:
                    unique[i] = _merge(job, kept)
                    log.append({"kept": job["job_id"], "dropped": kept["job_id"], "reason": why})
                break
        else:
            unique.append(job)
    return unique, log


class JobDB:
    """Shared structured job database that all swarm workers write into."""

    def __init__(self, store: Store):
        self.store = store

    def upsert(self, job: dict) -> tuple[dict, str]:
        """Insert or merge a normalised job. Returns (record, action) where action is
        inserted | merged | duplicate_of:<id>."""
        with self.store.lock("jobs"):
            existing = self.store.read("jobs", job["job_id"])
            if existing:
                changed = existing["content_hash"] != job["content_hash"]
                if changed:  # same posting re-fetched with new details: latest data wins
                    for k in JOB_FIELDS:
                        if job.get(k) not in (None, "", []):
                            existing[k] = job[k]
                    existing.setdefault("history", []).append(
                        {"at": now_iso(), "event": "content_changed", "previous_hash": existing["content_hash"]})
                merged = _merge(existing, job)
                self.store.write("jobs", merged["job_id"], merged)
                return merged, "merged"
            for other in self.store.all("jobs"):
                dup, why = is_duplicate(other, job)
                if dup:
                    merged = _merge(other, job)
                    self.store.write("jobs", other["job_id"], merged)
                    return merged, f"duplicate_of:{other['job_id']} ({why})"
            self.store.write("jobs", job["job_id"], job)
            return job, "inserted"

    def get(self, job_id: str) -> dict | None:
        return self.store.read("jobs", job_id)

    def save(self, job: dict) -> None:
        with self.store.lock("jobs"):
            self.store.write("jobs", job["job_id"], job)

    def all(self) -> list[dict]:
        return self.store.all("jobs")
