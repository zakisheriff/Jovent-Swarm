"""Job source adapters for public, documented, no-auth job feeds and ATS board APIs.

Sources that need login, have no public API, or forbid automated access (LinkedIn, Indeed,
Glassdoor, Wellfound, ...) are NOT scraped here; the orchestrator routes them to LLM agents
that use the host's web-search / browser tools with user handoff (see
references/job-source-strategy.md).

Only search keywords are ever sent to these services — never candidate personal data.
"""

from __future__ import annotations

import html
import json
import re
import threading
import time
import urllib.parse
import urllib.request
from email.utils import parsedate_to_datetime
from typing import Callable
from xml.etree import ElementTree as ET

from .jobs import strip_html
from .salary import parse_salary
from .text import norm

USER_AGENT = "JoventSwarm/1.0 (job-search skill; +https://github.com/zakisheriff/Jovent-Swarm)"
HttpGet = Callable[[str], str]


class RateLimiter:
    """Minimum interval between requests to the same host, shared across worker threads."""

    def __init__(self, min_interval: float = 1.0):
        self.min_interval, self._last, self._lock = min_interval, {}, threading.Lock()

    def wait(self, url: str) -> None:
        host = urllib.parse.urlsplit(url).netloc
        with self._lock:
            now = time.monotonic()
            ready = self._last.get(host, 0) + self.min_interval
            delay = max(0.0, ready - now)
            self._last[host] = max(now, ready)
        if delay:
            time.sleep(delay)


class SourceError(RuntimeError):
    def __init__(self, msg: str, retryable: bool = True):
        super().__init__(msg)
        self.retryable = retryable


_LIMITER = RateLimiter(1.0)


def http_get(url: str, timeout: float = 20.0) -> str:
    _LIMITER.wait(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json, application/rss+xml, */*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        raise SourceError(f"HTTP {e.code} from {urllib.parse.urlsplit(url).netloc}", retryable=e.code in (429, 500, 502, 503, 504)) from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise SourceError(f"network error: {e}", retryable=True) from e


def http_status(url: str, timeout: float = 15.0) -> tuple[int, str]:
    """Fetcher for verification.verify_job."""
    _LIMITER.wait(url)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(400_000).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


GENERIC_WORDS = {"developer", "developers", "engineer", "engineers", "engineering", "software", "senior", "junior", "mid",
                 "lead", "remote", "job", "jobs", "specialist", "the", "and", "of", "for", "in", "role", "position", "level"}


def _canon_text(text: str) -> set[str]:
    t = norm(text).replace("-", " ").replace("/", " ")
    for a, b in (("front end", "frontend"), ("back end", "backend"), ("full stack", "fullstack"),
                 ("machine learning", "machinelearning"), ("data science", "datascience")):
        t = t.replace(a, b)
    return set(re.findall(r"[a-z0-9+#.]+", t))


def _matches(text: str, keywords: list[str]) -> bool:
    """A listing matches a query when it contains every non-generic word of the query
    (\"frontend developer\" -> must mention frontend). Any one query matching is enough."""
    if not keywords:
        return True
    have = _canon_text(text)
    for k in keywords:
        want = _canon_text(k)
        core = want - GENERIC_WORDS or want
        if core <= have:
            return True
    return False


def _iso(ts) -> str | None:
    if ts in (None, ""):
        return None
    if isinstance(ts, (int, float)):
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts / 1000 if ts > 1e11 else ts))
    try:
        return parsedate_to_datetime(ts).isoformat()
    except (TypeError, ValueError):
        return str(ts)


# ------------------------------------------------------------------ adapters
# Each adapter: (params: dict, get: HttpGet) -> list[raw job dict for jobs.normalize_job]

def remotive(params: dict, get: HttpGet = http_get) -> list[dict]:
    q = urllib.parse.urlencode({k: v for k, v in {"search": params.get("query"), "category": params.get("category"),
                                                   "limit": params.get("limit", 50)}.items() if v})
    data = json.loads(get(f"https://remotive.com/api/remote-jobs?{q}"))
    out = []
    for j in data.get("jobs", []):
        if not _matches(j.get("title") or "",
                        params.get("keywords") or ([params["query"]] if params.get("query") else [])):
            continue
        out.append({"title": j.get("title"), "company": j.get("company_name"), "url": j.get("url"),
                    "description": j.get("description"), "location": j.get("candidate_required_location"),
                    "work_arrangement": "remote", "job_type": j.get("job_type"),
                    "employment_type": {"full_time": "full_time", "part_time": "part_time", "contract": "contract",
                                        "internship": "internship", "freelance": "freelance"}.get(j.get("job_type")),
                    "salary": j.get("salary") or None, "date_posted": j.get("publication_date"),
                    "tags": j.get("tags") or [], "source_id": str(j.get("id")), "industry": j.get("category")})
    return out


def remoteok(params: dict, get: HttpGet = http_get) -> list[dict]:
    tag = params.get("tag")
    data = json.loads(get("https://remoteok.com/api" + (f"?tag={urllib.parse.quote(tag)}" if tag else "")))
    out = []
    for j in data:
        if not isinstance(j, dict) or "position" not in j:
            continue  # first element is the API terms notice
        text = f"{j.get('position')} {' '.join(j.get('tags') or [])}"
        if not _matches(text, params.get("keywords") or ([params["query"]] if params.get("query") else [])):
            continue
        sal = None
        if j.get("salary_min") or j.get("salary_max"):
            sal = {"min": j.get("salary_min") or j.get("salary_max"), "max": j.get("salary_max") or j.get("salary_min"),
                   "currency": "USD", "period": "year", "raw": "salary_min/max", "uncertain": False}
        out.append({"title": j.get("position"), "company": j.get("company"), "url": j.get("url"),
                    "apply_url": j.get("apply_url") or j.get("url"), "description": j.get("description"),
                    "location": j.get("location") or "Remote", "work_arrangement": "remote", "salary": sal,
                    "date_posted": j.get("date"), "tags": j.get("tags") or [], "source_id": str(j.get("id"))})
    return out[: params.get("limit", 50)]


def arbeitnow(params: dict, get: HttpGet = http_get) -> list[dict]:
    out = []
    for page in range(1, int(params.get("pages", 1)) + 1):
        data = json.loads(get(f"https://www.arbeitnow.com/api/job-board-api?page={page}"))
        for j in data.get("data", []):
            if not _matches(j.get("title") or "", params.get("keywords") or ([params["query"]] if params.get("query") else [])):
                continue
            if params.get("remote_only") and not j.get("remote"):
                continue
            types = " ".join(j.get("job_types") or [])
            out.append({"title": j.get("title"), "company": j.get("company_name"), "url": j.get("url"),
                        "description": j.get("description"), "location": j.get("location"),
                        "work_arrangement": "remote" if j.get("remote") else None, "job_type": types,
                        "date_posted": _iso(j.get("created_at")), "tags": j.get("tags") or [], "source_id": j.get("slug")})
    return out[: params.get("limit", 50)]


def greenhouse(params: dict, get: HttpGet = http_get) -> list[dict]:
    board = params["board"]
    data = json.loads(get(f"https://boards-api.greenhouse.io/v1/boards/{urllib.parse.quote(board)}/jobs?content=true"))
    company = params.get("company") or board
    out = []
    for j in data.get("jobs", []):
        if not _matches(j.get("title", ""), params.get("keywords") or []):
            continue
        out.append({"title": j.get("title"), "company": company, "url": j.get("absolute_url"),
                    "description": strip_html(html.unescape(j.get("content") or "")),
                    "location": (j.get("location") or {}).get("name"), "date_posted": j.get("updated_at"),
                    "source_id": str(j.get("id")), "application_method": "greenhouse_form"})
    return out


def lever(params: dict, get: HttpGet = http_get) -> list[dict]:
    company = params["company_slug"]
    data = json.loads(get(f"https://api.lever.co/v0/postings/{urllib.parse.quote(company)}?mode=json"))
    out = []
    for j in data:
        if not _matches(j.get("text", ""), params.get("keywords") or []):
            continue
        cat = j.get("categories") or {}
        sr = j.get("salaryRange") or {}
        sal = None
        if sr.get("min") or sr.get("max"):
            per = {"per-year-salary": "year", "per-month-salary": "month", "per-hour-wage": "hour", "per-week-salary": "week"}.get(sr.get("interval"))
            sal = {"min": sr.get("min") or sr.get("max"), "max": sr.get("max") or sr.get("min"), "currency": sr.get("currency"),
                   "period": per, "raw": json.dumps(sr), "uncertain": per is None or not sr.get("currency")}
        wt = {"remote": "remote", "hybrid": "hybrid", "on-site": "onsite", "onsite": "onsite"}.get((j.get("workplaceType") or "").lower())
        out.append({"title": j.get("text"), "company": params.get("company") or company, "url": j.get("hostedUrl"),
                    "apply_url": j.get("applyUrl"), "description": j.get("descriptionPlain") or j.get("description"),
                    "location": cat.get("location"), "job_type": cat.get("commitment"), "work_arrangement": wt,
                    "salary": sal, "date_posted": _iso(j.get("createdAt")), "source_id": j.get("id"),
                    "application_method": "lever_form"})
    return out


def ashby(params: dict, get: HttpGet = http_get) -> list[dict]:
    org = params["org"]
    data = json.loads(get(f"https://api.ashbyhq.com/posting-api/job-board/{urllib.parse.quote(org)}?includeCompensation=true"))
    out = []
    for j in data.get("jobs", []):
        if not _matches(j.get("title", ""), params.get("keywords") or []):
            continue
        wt = {"remote": "remote", "hybrid": "hybrid", "onsite": "onsite"}.get((j.get("workplaceType") or "").lower()) or ("remote" if j.get("isRemote") else None)
        comp = (j.get("compensation") or {}).get("compensationTierSummary")
        out.append({"title": j.get("title"), "company": params.get("company") or org, "url": j.get("jobUrl"),
                    "apply_url": j.get("applyUrl"), "description": j.get("descriptionPlain") or j.get("descriptionHtml"),
                    "location": j.get("location"), "work_arrangement": wt,
                    "employment_type": {"FullTime": "full_time", "PartTime": "part_time", "Intern": "internship",
                                        "Contract": "contract", "Temporary": "temporary"}.get(j.get("employmentType")),
                    "salary": parse_salary(comp) if comp else None, "date_posted": j.get("publishedAt"),
                    "source_id": j.get("id"), "application_method": "ashby_form"})
    return out


def weworkremotely(params: dict, get: HttpGet = http_get) -> list[dict]:
    cat = params.get("category")
    url = f"https://weworkremotely.com/categories/{cat}.rss" if cat else "https://weworkremotely.com/remote-jobs.rss"
    root = ET.fromstring(get(url))
    out = []
    for item in root.iter("item"):
        raw_title = item.findtext("title") or ""
        company, _, title = raw_title.partition(":")
        if not title:
            company, title = None, raw_title
        if not _matches(title, params.get("keywords") or ([params["query"]] if params.get("query") else [])):
            continue
        out.append({"title": title.strip(), "company": (company or "").strip() or None, "url": item.findtext("link"),
                    "description": item.findtext("description"), "location": item.findtext("region") or "Remote",
                    "work_arrangement": "remote", "job_type": item.findtext("type"),
                    "date_posted": _iso(item.findtext("pubDate")), "source_id": item.findtext("guid")})
    return out[: params.get("limit", 50)]


ADAPTERS: dict[str, Callable] = {
    "remotive": remotive, "remoteok": remoteok, "arbeitnow": arbeitnow, "weworkremotely": weworkremotely,
    "greenhouse": greenhouse, "lever": lever, "ashby": ashby,
}

# Sources that require an LLM agent with web-search/browser tools (no public no-auth API).
AGENT_SOURCES = {
    "linkedin": "LinkedIn Jobs — public search pages only; stop at login walls and hand off to the user.",
    "indeed": "Indeed — use web search for indexed listings; do not bypass bot checks.",
    "glassdoor": "Glassdoor — often login-gated; collect only publicly visible data.",
    "wellfound": "Wellfound (AngelList Talent) — login-gated for applying; discovery via public pages.",
    "company_careers": "Official company career pages found by company-research agents.",
    "web_search": "Search-engine-indexed listings (site: queries on ATS domains such as boards.greenhouse.io, jobs.lever.co, jobs.ashbyhq.com).",
}


def fetch(source: str, params: dict, get: HttpGet = http_get) -> list[dict]:
    if source not in ADAPTERS:
        raise SourceError(f"no adapter for {source!r}; it must be handled by an agent worker", retryable=False)
    return ADAPTERS[source](params, get)
