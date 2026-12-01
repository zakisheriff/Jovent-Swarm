"""Resume / CV text extraction and heuristic structuring.

Supported: .txt .md .markdown .rtf(plain) .docx (stdlib zip/xml), .pdf (pypdf if installed,
otherwise the `pdftotext` binary). Every field produced here is tagged ``ai_extracted`` — the
candidate must confirm it before it is treated as verified. The original file is never modified.
"""

from __future__ import annotations

import datetime as _dt
import re
import shutil
import subprocess
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from .text import extract_skills, split_list, canonical_skill

SUPPORTED = {".txt", ".md", ".markdown", ".text", ".docx", ".pdf", ".rtf"}


class ExtractionError(RuntimeError):
    pass


def extract_text(path: str | Path) -> str:
    p = Path(path).expanduser()
    if not p.exists():
        raise ExtractionError(f"file not found: {p}")
    ext = p.suffix.lower()
    if ext not in SUPPORTED:
        raise ExtractionError(f"unsupported resume format {ext!r}; supported: {sorted(SUPPORTED)}")
    if ext == ".docx":
        return _docx_text(p)
    if ext == ".pdf":
        return _pdf_text(p)
    raw = p.read_text(encoding="utf-8", errors="replace")
    if ext == ".rtf":
        raw = re.sub(r"\\[a-z]+-?\d* ?|[{}]", "", raw)
    return raw


def _docx_text(p: Path) -> str:
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(p) as z:
            xml = z.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as e:
        raise ExtractionError(f"not a valid .docx: {e}") from e
    root = ET.fromstring(xml)
    lines = []
    for para in root.iter(f"{ns}p"):
        txt = "".join(t.text or "" for t in para.iter(f"{ns}t"))
        lines.append(txt)
    return "\n".join(lines)


def _pdf_text(p: Path) -> str:
    try:
        from pypdf import PdfReader  # type: ignore
        return "\n".join((page.extract_text() or "") for page in PdfReader(str(p)).pages)
    except ImportError:
        pass
    if shutil.which("pdftotext"):
        out = subprocess.run(["pdftotext", "-layout", str(p), "-"], capture_output=True, text=True, timeout=60)
        if out.returncode == 0:
            return out.stdout
    raise ExtractionError(
        "PDF extraction needs `pip install pypdf` or poppler's `pdftotext` (brew install poppler). "
        "Alternatively the host agent may read the PDF itself and pass the text with --text-file."
    )


# ------------------------------------------------------------------ parsing

SECTION_ALIASES = {
    "summary": ["summary", "professional summary", "profile", "about", "about me", "objective", "career objective"],
    "experience": ["experience", "work experience", "employment", "employment history", "professional experience", "work history", "internships", "internship"],
    "education": ["education", "academic background", "qualifications", "academic qualifications"],
    "skills": ["skills", "technical skills", "core skills", "key skills", "competencies", "tech stack", "technologies"],
    "projects": ["projects", "personal projects", "selected projects", "portfolio"],
    "certifications": ["certifications", "certificates", "licenses", "licenses & certifications", "courses"],
    "achievements": ["achievements", "awards", "honors", "honours", "accomplishments"],
    "languages": ["languages", "spoken languages"],
}
_HEADING_TO_SECTION = {a: s for s, al in SECTION_ALIASES.items() for a in al}

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
URL_RE = re.compile(r"(?:https?://)?(?:www\.)?[\w-]+(?:\.[\w-]+)+(?:/[\w\-./?%&=#]*)?", re.I)
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
DATE_RANGE_RE = re.compile(
    r"(?P<sm>[A-Za-z]{3,9}\.?\s+)?(?P<sy>(?:19|20)\d{2})\s*(?:-|–|—|to)\s*"
    r"(?:(?P<em>[A-Za-z]{3,9}\.?\s+)?(?P<ey>(?:19|20)\d{2})|(?P<present>present|current|now|today))",
    re.I,
)


WEB_TLDS = {"com", "dev", "io", "me", "net", "org", "app", "co", "ai", "xyz", "site", "tech", "page", "lk", "uk", "in",
            "us", "ca", "au", "de", "fr", "nl", "sg", "info", "pro", "design", "studio", "portfolio", "vercel", "github"}


def _looks_like_url(u: str) -> bool:
    if u.lower().startswith(("http://", "https://", "www.")):
        return True
    host = u.split("/")[0].lower()
    tld = host.rsplit(".", 1)[-1]
    return tld in WEB_TLDS and canonical_skill(host) == host and host not in ("next.js", "node.js", "vue.js", "react.js", "express.js")


def _field(value, confidence: float = 0.7):
    return {"value": value, "provenance": "ai_extracted", "confidence": confidence}


def split_sections(text: str) -> dict[str, str]:
    sections: dict[str, list[str]] = {"_header": []}
    current = "_header"
    for line in text.splitlines():
        stripped = line.strip().strip("#").strip().rstrip(":").strip()
        key = _HEADING_TO_SECTION.get(stripped.lower())
        if key and len(stripped) < 40:
            current = key
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return {k: "\n".join(v).strip() for k, v in sections.items() if "\n".join(v).strip()}


def _month(s: str | None) -> int:
    if not s:
        return 1
    return MONTHS.get(s.strip(" .").lower()[:3], 1)


def estimate_years_experience(experience_text: str, today: _dt.date | None = None) -> float | None:
    """Sum of non-overlapping date ranges in the experience section, in years."""
    today = today or _dt.date.today()
    ranges = []
    for m in DATE_RANGE_RE.finditer(experience_text):
        start = (int(m["sy"]), _month(m["sm"]))
        end = (today.year, today.month) if m["present"] else (int(m["ey"]), _month(m["em"]) if m["em"] else 12)
        s, e = start[0] * 12 + start[1], end[0] * 12 + end[1]
        if e >= s:
            ranges.append((s, e))
    if not ranges:
        return None
    ranges.sort()
    merged = [list(ranges[0])]
    for s, e in ranges[1:]:
        if s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    months = sum(e - s + 1 for s, e in merged)
    return round(months / 12, 1)


def _entries(section_text: str) -> list[str]:
    blocks = [b.strip() for b in re.split(r"\n\s*\n", section_text) if b.strip()]
    if len(blocks) <= 1:
        blocks = [l.strip(" -•*") for l in section_text.splitlines() if l.strip(" -•*")]
    return blocks


def parse_resume_text(text: str, source_file: str | None = None) -> dict:
    """Heuristically structure resume text. Output feeds ``profile.new_profile_from_extraction``."""
    sections = split_sections(text)
    header = sections.get("_header", "")
    head_lines = [l.strip() for l in header.splitlines() if l.strip()]

    emails = EMAIL_RE.findall(text)
    no_email = EMAIL_RE.sub(" ", text)
    urls = [u for u in URL_RE.findall(no_email) if _looks_like_url(u)]
    phones = [p.strip() for p in PHONE_RE.findall(header or text) if sum(c.isdigit() for c in p) >= 9]

    def pick(domain: str):
        for u in urls:
            if domain in u.lower():
                return u if u.startswith("http") else "https://" + u
        return None

    linkedin, github = pick("linkedin.com"), pick("github.com")
    other_urls = [u if u.startswith("http") else "https://" + u for u in urls
                  if "linkedin.com" not in u.lower() and "github.com" not in u.lower()]

    name = None
    for l in head_lines[:3]:
        if not EMAIL_RE.search(l) and not PHONE_RE.search(l) and 1 < len(l.split()) <= 5 and not any(ch.isdigit() for ch in l):
            name = l.strip("# ")
            break

    skills_section = sections.get("skills", "")
    listed = [canonical_skill(s) for s in split_list(re.sub(r"^[^:\n]{2,30}:", "", skills_section, flags=re.M))]
    listed = [s for s in listed if 1 <= len(s) <= 40]
    mentioned = extract_skills(text)
    skills = list(dict.fromkeys(listed + mentioned))

    exp_text = sections.get("experience", "")
    years = estimate_years_experience(exp_text) if exp_text else None
    languages = split_list(sections.get("languages", ""))

    return {
        "source_file": source_file,
        "personal": {
            "full_name": _field(name, 0.6) if name else None,
            "email": _field(emails[0], 0.95) if emails else None,
            "phone": _field(phones[0], 0.8) if phones else None,
            "linkedin": _field(linkedin, 0.95) if linkedin else None,
            "github": _field(github, 0.95) if github else None,
            "portfolio": _field(other_urls[0], 0.5) if other_urls else None,
        },
        "professional": {
            "summary": _field(sections.get("summary"), 0.8) if sections.get("summary") else None,
            "experience": [_field(e, 0.7) for e in _entries(exp_text)],
            "education": [_field(e, 0.7) for e in _entries(sections.get("education", ""))],
            "projects": [_field(e, 0.7) for e in _entries(sections.get("projects", ""))],
            "certifications": [_field(e, 0.7) for e in _entries(sections.get("certifications", ""))],
            "achievements": [_field(e, 0.7) for e in _entries(sections.get("achievements", ""))],
            "languages": [_field(l, 0.7) for l in languages],
            "technical_skills": [_field(s, 0.75 if s in listed else 0.55) for s in skills],
            "years_experience": _field(years, 0.5) if years is not None else None,
        },
        "sections_found": sorted(k for k in sections if k != "_header"),
    }
