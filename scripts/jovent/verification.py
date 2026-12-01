"""Job verification and recruitment-fraud heuristics.

A job is only ``verified`` when its original listing was actually fetched and looked active.
Every check performed is recorded; unchecked items are never reported as passed.
"""

from __future__ import annotations

import re
from typing import Callable
from urllib.parse import urlsplit

from .salary import normalise
from .storage import now_iso
from .text import norm

FREE_EMAIL = r"@(gmail|yahoo|hotmail|outlook|aol|proton|protonmail|icloud|mail|yandex)\.(com|me|ru)"
SCAM_PATTERNS = [
    ("payment_request", r"(pay|deposit|fee|purchase|buy)\s+(a\s+|an\s+|the\s+|for\s+)?(registration|training|starter|equipment|kit|processing|application)\s*(fee|kit|cost)?|send\s+(money|payment)|wire\s+transfer|gift\s*cards?|western union|moneygram"),
    ("crypto_payment", r"\b(bitcoin|usdt|crypto(currency)?)\b.*\b(pay|deposit|send)\b|\b(pay|deposit|send)\b.*\b(bitcoin|usdt)\b"),
    ("off_platform_chat", r"\b(telegram|whatsapp|signal|google hangouts|wickr)\b.*\b(interview|contact|message|apply|recruiter)\b|\b(interview|contact|apply)\b.*\b(telegram|whatsapp|hangouts)\b"),
    ("sensitive_data_request", r"\b(social security number|ssn|bank account (number|details)|routing number|credit card|passport (copy|number|scan)|national id)\b.*\b(apply|application|send|provide|submit)\b|\b(send|provide|submit)\b.{0,40}\b(ssn|bank details|bank account|passport)\b"),
    ("check_cashing", r"(cash|deposit)\s+(a\s+|the\s+)?(check|cheque)|reshipping|package forwarding"),
    ("guaranteed_income", r"(?<!not )(?<!no )guaranteed (income|job offer|job|employment|job placement)\b|earn \$?\d[\d,]*\s*(per|a)\s*(day|week) from home|no experience.{0,30}high (pay|income)|get rich"),
    ("urgency_pressure", r"(act now|limited slots|immediate hire.{0,20}no interview|hired (today|immediately) without)"),
]
SUSPICIOUS_TLDS = {".xyz", ".top", ".click", ".loan", ".work", ".buzz", ".gq", ".tk", ".ml", ".cf", ".ga"}
URL_SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "cutt.ly", "rb.gy"}
EXPIRED_PATTERNS = r"(no longer (accepting|available|open)|position (has been )?(filled|closed)|job (is )?(expired|closed)|this job has expired|posting has closed|404|page not found)"

# Unrealistic: annualised USD above this for non-executive titles
UNREALISTIC_USD_YEAR = 600_000


def fraud_flags(job: dict) -> list[dict]:
    text = f"{job.get('title') or ''}\n{job.get('description') or ''}"
    flags = []
    for name, pat in SCAM_PATTERNS:
        m = re.search(pat, text, re.I | re.S)
        if m:
            flags.append({"flag": name, "severity": "high", "evidence": m.group(0)[:120]})
    if re.search(FREE_EMAIL, text, re.I) and re.search(r"\b(send|email|apply|cv|resume)\b", text, re.I):
        flags.append({"flag": "free_email_contact", "severity": "medium",
                      "evidence": "applications go to a free webmail address"})
    for key in ("apply_url", "url"):
        u = job.get(key)
        if not u:
            continue
        host = urlsplit(u).netloc.lower().removeprefix("www.")
        if host in URL_SHORTENERS:
            flags.append({"flag": "url_shortener", "severity": "medium", "evidence": host})
        if any(host.endswith(t) for t in SUSPICIOUS_TLDS):
            flags.append({"flag": "suspicious_tld", "severity": "medium", "evidence": host})
        if re.fullmatch(r"\d+\.\d+\.\d+\.\d+(:\d+)?", host):
            flags.append({"flag": "ip_address_url", "severity": "high", "evidence": host})
        if u.startswith("http://"):
            flags.append({"flag": "insecure_url", "severity": "low", "evidence": u[:80]})
    sal = job.get("salary")
    if sal and sal.get("max") and sal.get("currency") and sal.get("period"):
        usd = normalise(sal["max"], sal["currency"], sal["period"], to_currency="USD", to_period="year")["value"]
        exec_title = re.search(r"\b(chief|cto|ceo|cfo|vp|vice president|director|head of|principal|partner)\b", norm(job.get("title")))
        if usd and usd > UNREALISTIC_USD_YEAR and not exec_title:
            flags.append({"flag": "unrealistic_compensation", "severity": "medium", "evidence": f"~${usd:,.0f}/yr"})
        if usd and sal["period"] in ("hour", "day") and usd > 400_000 and re.search(r"entry|no experience|data entry|assistant", norm(job.get("title"))):
            flags.append({"flag": "unrealistic_compensation", "severity": "high", "evidence": f"~${usd:,.0f}/yr for entry-level"})
    if not job.get("company"):
        flags.append({"flag": "missing_company", "severity": "medium", "evidence": "no employer named"})
    return flags


Fetcher = Callable[[str], tuple[int, str]]  # url -> (status_code, body_text)


def verify_job(job: dict, fetcher: Fetcher | None = None, company_domain_check: Callable[[str], bool] | None = None) -> dict:
    """Run verification checks. ``fetcher`` is injected (real HTTP in production, mocks in tests)."""
    checks, flags = [], fraud_flags(job)
    status = "unverified"
    if fetcher and job.get("url"):
        try:
            code, body = fetcher(job["url"])
            alive = 200 <= code < 400
            expired = (code in (404, 410)) or bool(re.search(EXPIRED_PATTERNS, body or "", re.I))
            title_present = bool(job.get("title")) and norm(job["title"])[:25] in norm(body)
            checks.append({"check": "listing_accessible", "passed": alive, "detail": f"HTTP {code}"})
            checks.append({"check": "listing_active", "passed": alive and not expired})
            checks.append({"check": "title_on_page", "passed": title_present})
            if expired:
                status = "expired"
            elif alive and title_present:
                status = "verified"
            elif alive:
                status = "partially_verified"
        except Exception as e:  # network errors are recorded, not fatal
            checks.append({"check": "listing_accessible", "passed": False, "detail": f"error: {type(e).__name__}"})
    else:
        checks.append({"check": "listing_accessible", "passed": None, "detail": "not checked"})
    if company_domain_check and job.get("company"):
        ok = company_domain_check(job["company"])
        checks.append({"check": "company_exists", "passed": ok})
        if status == "verified" and not ok:
            status = "partially_verified"
    official = (job.get("source") or "").startswith(("greenhouse", "lever", "ashby", "company"))
    checks.append({"check": "official_source", "passed": official})
    if status == "verified" and not official and (job.get("source") or "") not in ("remotive", "remoteok", "arbeitnow", "weworkremotely"):
        status = "partially_verified"
    if any(f["severity"] == "high" for f in flags) or len([f for f in flags if f["severity"] == "medium"]) >= 2:
        status = "suspicious"
    return {"status": status, "checks": checks, "flags": flags, "checked_at": now_iso()}


def is_application_ready(job: dict) -> tuple[bool, str]:
    st = (job.get("verification") or {}).get("status")
    if st == "verified":
        return True, "verified"
    if st == "partially_verified":
        return True, "partially verified — review checks before applying"
    return False, f"verification status is {st!r}; re-verify or confirm manually before applying"
