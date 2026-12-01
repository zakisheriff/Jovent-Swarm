"""Text utilities: normalisation, skill vocabulary and skill extraction."""

from __future__ import annotations

import re
from typing import Iterable

# Canonical skill -> aliases. Deliberately broad across industries; extend freely.
SKILL_ALIASES: dict[str, list[str]] = {
    # languages
    "python": ["python3", "py"], "javascript": ["js", "ecmascript"], "typescript": ["ts"],
    "java": [], "c#": ["csharp", "c sharp"], "c++": ["cpp"], "c": [], "go": ["golang"], "rust": [],
    "ruby": [], "php": [], "swift": [], "kotlin": [], "scala": [], "r": [], "dart": [], "sql": [],
    "bash": ["shell scripting", "shell"], "html": ["html5"], "css": ["css3"],
    # web / frameworks
    "react": ["react.js", "reactjs"], "next.js": ["nextjs", "next js"], "vue": ["vue.js", "vuejs"],
    "angular": [], "svelte": [], "node.js": ["nodejs", "node"], "express": ["express.js"],
    "django": [], "flask": [], "fastapi": [], "spring": ["spring boot"], "rails": ["ruby on rails"],
    ".net": ["dotnet", "asp.net"], "react native": [], "flutter": [], "tailwind": ["tailwindcss"],
    "graphql": [], "rest api": ["rest", "restful", "rest apis"], "redux": [],
    # data / ai
    "machine learning": ["ml"], "deep learning": [], "nlp": ["natural language processing"],
    "computer vision": [], "pytorch": [], "tensorflow": [], "scikit-learn": ["sklearn"],
    "pandas": [], "numpy": [], "llm": ["llms", "large language models"], "langchain": [],
    "data analysis": ["data analytics"], "statistics": [], "spark": ["apache spark", "pyspark"],
    "tableau": [], "power bi": ["powerbi"], "excel": ["microsoft excel"], "etl": [],
    # infra
    "aws": ["amazon web services"], "gcp": ["google cloud"], "azure": [], "docker": [],
    "kubernetes": ["k8s"], "terraform": [], "ci/cd": ["cicd", "continuous integration"],
    "linux": [], "git": ["github", "gitlab"], "postgresql": ["postgres"], "mysql": [],
    "mongodb": ["mongo"], "redis": [], "firebase": [], "supabase": [], "kafka": [],
    # design / product / business
    "figma": [], "ui design": ["ui/ux", "ux design", "user interface design"], "product management": [],
    "agile": ["scrum"], "project management": [], "jira": [], "seo": [], "copywriting": [],
    "content writing": [], "social media marketing": [], "digital marketing": [], "salesforce": [],
    "customer service": ["customer support"], "sales": [], "accounting": [], "bookkeeping": [],
    "quickbooks": [], "financial analysis": [], "recruiting": ["talent acquisition"],
    "communication": ["communication skills"], "leadership": [], "teamwork": ["collaboration"],
    "problem solving": ["problem-solving"], "testing": ["qa", "quality assurance", "unit testing"],
    "cybersecurity": ["security", "infosec"], "networking": [], "autocad": [], "nursing": [],
    "teaching": [], "data entry": [],
}

_ALIAS_TO_CANON: dict[str, str] = {}
for canon, aliases in SKILL_ALIASES.items():
    _ALIAS_TO_CANON[canon] = canon
    for a in aliases:
        _ALIAS_TO_CANON[a] = canon

# Short / ambiguous tokens only count when they appear in an explicit skills list.
AMBIGUOUS = {"c", "r", "go", "ts", "js", "py", "ml", "node", "rest", "shell", "security", "qa", "sales", "teaching"}


def norm(s: str | None) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def canonical_skill(s: str) -> str:
    n = norm(s).strip(" ,;:-•*").rstrip(".")
    return _ALIAS_TO_CANON.get(n, n)


def _pattern(term: str) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9+#.])" + re.escape(term) + r"(?![a-z0-9+#])", re.I)


_PATTERNS = sorted(((t, _pattern(t)) for t in _ALIAS_TO_CANON), key=lambda x: -len(x[0]))


def extract_skills(text: str, allow_ambiguous: bool = False) -> list[str]:
    """Find known skills mentioned in free text. Returns canonical names, ordered by first mention."""
    found: dict[str, int] = {}
    low = text.lower()
    for term, pat in _PATTERNS:
        if term in AMBIGUOUS and not allow_ambiguous:
            continue
        m = pat.search(low)
        if m:
            canon = _ALIAS_TO_CANON[term]
            found[canon] = min(found.get(canon, m.start()), m.start())
    return [k for k, _ in sorted(found.items(), key=lambda kv: kv[1])]


def split_list(text: str) -> list[str]:
    parts = re.split(r"[,;|•·\n\t]|\s{2,}|\s-\s|/(?=\s)", text)
    return [p.strip(" .:-*") for p in parts if p.strip(" .:-*")]


def tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+#]+", norm(text)))


def jaccard(a: Iterable, b: Iterable) -> float:
    a, b = set(a), set(b)
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def shingles(text: str, k: int = 3) -> set[str]:
    words = re.findall(r"[a-z0-9]+", norm(text))
    if len(words) < k:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i:i + k]) for i in range(len(words) - k + 1)}
