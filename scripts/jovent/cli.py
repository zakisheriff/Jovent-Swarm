"""`jovent` command-line interface — the single entry point agents and humans use."""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import sys
from pathlib import Path

from . import PRODUCT, TAGLINE, __version__
from . import profile as P
from .answers import AnswerBank
from .applications import Applications, ApprovalError, TransitionError
from .documents import check_claims, fact_pack, save_document, tailor_resume
from .jobs import JobDB
from .matching import DISCLAIMER, rank, score_job
from .orchestrator import MODES, SCALES, SKILL_ROOT, Orchestrator
from .resume import ExtractionError, extract_text, parse_resume_text
from .storage import Store
from .verification import is_application_ready, verify_job


def out(obj, as_json: bool = True) -> None:
    if as_json and not isinstance(obj, str):
        print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    else:
        print(obj)


def _profile(store, args):
    return P.load(store, getattr(args, "candidate", None))


def _json_arg(s: str):
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        return s


# ------------------------------------------------------------------ commands

ANY_WORDS = {"any", "all", "anywhere", "worldwide", "global", "no preference", "skip", "none", "-", ""}


def _split(text: str | None) -> list[str]:
    return [p.strip() for p in (text or "").replace(";", ",").replace("/", ",").split(",") if p.strip()]


def _arrangements(text: str | None) -> list[str]:
    if (text or "").strip().lower() in ANY_WORDS:
        return []
    out = []
    for p in _split(text.replace(" or ", ",").replace(" and ", ",")):
        k = p.lower().replace("-", "").replace(" ", "")
        k = {"wfh": "remote", "office": "onsite", "inoffice": "onsite", "inperson": "onsite"}.get(k, k)
        if k not in P.WORK_ARRANGEMENTS:
            raise ValueError(f"unknown work arrangement {p!r}; use remote, hybrid, onsite or any")
        out.append(k)
    return list(dict.fromkeys(out))


ROLE_ALIASES = {
    "se": "Software Engineer", "swe": "Software Engineer", "sde": "Software Engineer", "software eng": "Software Engineer",
    "ml": "Machine Learning Engineer", "ml engineer": "Machine Learning Engineer", "ai": "AI Engineer",
    "ds": "Data Scientist", "da": "Data Analyst", "qa": "QA Engineer", "fe": "Frontend Developer",
    "be": "Backend Developer", "fullstack": "Full Stack Developer", "full stack": "Full Stack Developer",
    "web dev": "Web Developer", "app dev": "App Developer", "ui/ux": "UI/UX Designer", "ux": "UX Designer",
    "devops": "DevOps Engineer", "pm": "Product Manager",
}
AUTO_ROLE = ("whatever", "wtv", "anything", "best", "suggest", "fits my", "match my", "my resume", "you find", "u find", "auto")

ROLE_RULES = [  # (role, skills that point to it, how many needed)
    ("Frontend Developer", {"react", "next.js", "vue", "angular", "svelte", "html", "css", "tailwind", "typescript"}, 2),
    ("Backend Developer", {"node.js", "express", "django", "flask", "fastapi", "spring", "rails", ".net", "postgresql", "mongodb"}, 2),
    ("Full Stack Developer", {"react", "next.js", "vue", "node.js", "express", "django", "postgresql", "mongodb"}, 3),
    ("Machine Learning Engineer", {"machine learning", "deep learning", "pytorch", "tensorflow", "scikit-learn", "nlp", "llm"}, 2),
    ("Data Analyst", {"data analysis", "sql", "excel", "tableau", "power bi", "pandas", "statistics"}, 2),
    ("Mobile App Developer", {"swift", "kotlin", "flutter", "react native", "dart"}, 1),
    ("DevOps Engineer", {"aws", "gcp", "azure", "docker", "kubernetes", "terraform", "ci/cd"}, 3),
]


def suggest_roles(prof: dict, limit: int = 4) -> list[str]:
    """Roles the resume genuinely supports, strongest first. Always includes Software Engineer for tech profiles."""
    from .text import canonical_skill
    skills = {canonical_skill(x) for x in (P.get(prof, "professional.technical_skills") or [])}
    scored = sorted(((len(skills & need), role) for role, need, k in ROLE_RULES if len(skills & need) >= k), reverse=True)
    roles = [r for _, r in scored]
    if roles:
        roles.append("Software Engineer")
    return list(dict.fromkeys(roles))[:limit]


def _roles(text: str | None, prof: dict) -> tuple[list[str], list[str]]:
    """Parse the user's roles; expand short forms; add resume-based roles when asked ("or whatever fits")."""
    raw = (text or "").replace(" or ", ",").replace(" and ", ",")
    wants_auto = any(w in raw.lower() for w in AUTO_ROLE)
    roles = []
    for p in [x.strip() for x in raw.replace(";", ",").split(",") if x.strip()]:
        if any(w in p.lower() for w in AUTO_ROLE):
            continue
        roles.append(ROLE_ALIASES.get(p.lower(), p if p[:1].isupper() else p.title()))
    suggested = suggest_roles(prof) if (wants_auto or not roles) else []
    return list(dict.fromkeys(roles + suggested)), suggested


def _pay(text: str | None) -> dict | None:
    if (text or "").strip().lower() in ANY_WORDS:
        return None
    from .salary import parse_salary
    s = parse_salary(text)
    if not s:
        raise ValueError(f"could not read a pay amount from {text!r}; e.g. '3000 USD per month' or 'skip'")
    if not s["currency"]:
        raise ValueError(f"pay {text!r} needs a currency, e.g. '1-5k USD' or '3000 GBP per month'")
    period, assumed = s["period"], False
    if not period:  # "1-5k USD": assume from size, show it back to the user for confirmation
        top = s["max"]
        period = "hour" if top < 300 else ("month" if top < 25_000 else "year")
        assumed = True
    return {"minimum": s["min"], "preferred": s["max"] if s["max"] > s["min"] else None,
            "currency": s["currency"], "period": period, "period_assumed": assumed}


def _count(text) -> int:
    """'50', '100 jobs', 'any' -> int (default 30, max 300)."""
    import re as _re
    m = _re.search(r"\d+", str(text or ""))
    return max(5, min(300, int(m.group()))) if m else 30


def cmd_start(store, args):
    """One-shot onboarding + search from the five first-run answers."""
    try:
        work, pay = _arrangements(args.work), _pay(args.pay)
    except ValueError as e:
        out({"error": str(e), "ask_user_again": True})
        return 2
    countries = [] if (args.countries or "").strip().lower() in ANY_WORDS else [
        c.upper() if len(c) <= 3 else c.title() for c in _split(args.countries)]

    # profile: import the resume, or reuse the only existing profile
    if args.resume or args.resume_text_file:
        try:
            text = Path(args.resume_text_file).read_text() if args.resume_text_file else extract_text(args.resume)
        except ExtractionError as e:
            out({"error": str(e), "hint": "read the resume yourself and pass --resume-text-file"})
            return 2
        src = str(Path(args.resume).expanduser().resolve()) if args.resume else None
        prof = P.from_extraction(parse_resume_text(text, source_file=src), args.candidate)
    else:
        try:
            prof = _profile(store, args)
        except LookupError:
            out({"error": "no resume yet: pass --resume <file>", "ask_user_again": True})
            return 2
    titles, suggested = _roles(args.jobs, prof)
    if not titles:
        out({"error": "could not find roles in the resume; ask which job roles to look for", "ask_user_again": True})
        return 2
    prefs = prof["preferences"]
    prefs["target_titles"] = titles
    prefs["work_arrangements"] = work
    prefs["preferred_countries"] = countries
    if pay:
        prefs["salary"] = {k: v for k, v in pay.items() if k != "period_assumed"}
    v = P.validate(prof)
    if not v["valid"]:
        out({"error": "profile invalid", "details": v["errors"]})
        return 2
    P.save(store, prof)

    g = lambda path: P.get(prof, path)
    exp = g("professional.experience") or []
    summary = {
        "name": g("personal.full_name"), "email": g("personal.email"), "location": g("personal.location"),
        "years_experience": g("professional.years_experience"),
        "top_skills": (g("professional.technical_skills") or [])[:10],
        "latest_role": (exp[0].splitlines()[0][:120] if exp else None),
        "looking_for": titles, "suggested_from_resume": suggested,
        "work": work or ["any"], "countries": countries or ["anywhere"], "jobs_wanted": _count(args.count),
        "pay": (f"{pay['minimum']:,.0f}" + (f"-{pay['preferred']:,.0f}" if pay.get("preferred") else "")
                + f" {pay['currency']}/{pay['period']}" + (" (period assumed, confirm)" if pay["period_assumed"] else "")
                if pay else "not set"),
    }
    result = {"candidate_id": prof["candidate_id"], "profile_summary": summary,
              "confirm_with_user": "Show profile_summary in 5 short lines and ask 'Correct?' once. On yes: profile confirm --path all."}
    if args.no_search:
        out(result)
        return 0

    orch = Orchestrator(store)
    n = _count(args.count)
    req = {"queries": titles, "max_queries": 6 if n <= 30 else 8 if n <= 60 else 10 if n <= 100 else 12,
           "per_task_limit": min(60, max(15, n // 2)), "scale": args.scale, "target_jobs": n, "refresh": args.refresh,
           "agent_sources": ["web_search", "company_careers"] + (["linkedin", "indeed", "wellfound"] if n >= 50 else [])}
    run = orch.create_run(prof, req, "discover")
    stats = orch.run_adapter_tasks(run["run_id"])
    briefs = orch.claim_agent_tasks(run["run_id"])
    briefs_path = store.home / "runs" / f"{run['run_id']}.briefs.json"
    briefs_path.write_text(json.dumps(briefs, indent=2))
    result.update({
        "run_id": run["run_id"], "jobs_wanted": n, "concurrency": run["concurrency"], "scale": run["scale"],
        "public_boards": {"tasks_done": stats["done"], "tasks_failed": stats["failed"],
                          "jobs_found": len(orch.load(run["run_id"])["job_ids"])},
        "agent_briefs": {"count": len(briefs), "file": str(briefs_path)},
        "next": [
            "Do this now, automatically, without asking the user: dispatch ONE worker per brief in agent_briefs.file, "
            "all in parallel, using your runtime's native feature — in Antigravity you MUST call the native `swarm` tool "
            "(`swarm(action=\"title\", ...)` then `swarm(action=\"add\", ...)` for each brief, NEVER `invoke_subagent`); "
            "in Claude Code use the Agent tool; in Codex use Codex sub-agents. Each brief is self-contained. Never ask the user to start agents or type /swarm.",
            f"Then: run claim --run {run['run_id']} for any remaining tasks and dispatch those too, until run progress shows none pending.",
            f"When they finish: evaluate --run {run['run_id']} --top {n}",
            f"If fewer than {n} good jobs come back, start another round yourself: run create --query <more roles or "
            f"nearby titles> then the same steps. Stop when you reach {n} or sources run dry, and say which.",
            "Show the ranked jobs. The user approves with: decide approve --job <id>",
        ],
    })
    out(result)


def cmd_doctor(store, args):
    pdf = "pypdf" if _has("pypdf") else ("pdftotext" if shutil.which("pdftotext") else None)
    install = {name: (Path(p).expanduser() / "jovent-swarm").exists() for name, p in
               {"claude_code_user": "~/.claude/skills", "codex_user": "~/.codex/skills"}.items()}
    report = {
        "product": PRODUCT, "version": __version__, "tagline": TAGLINE,
        "python": platform.python_version(), "python_ok": sys.version_info >= (3, 10),
        "data_home": str(store.home), "skill_root": str(SKILL_ROOT),
        "resume_formats": {"txt/md/docx": True, "pdf": pdf or "missing — pip install pypdf (or brew install poppler)"},
        "skill_installed": install,
        "adapter_sources": ["remotive", "remoteok", "weworkremotely", "arbeitnow", "greenhouse", "lever", "ashby"],
        "agent_sources_need": "host web-search / browser tools (see references/browser-automation.md)",
        "profiles": store.list("profiles"),
    }
    out(report)


def _has(mod):
    try:
        __import__(mod)
        return True
    except ImportError:
        return False


def cmd_profile(store, args):
    a = args.action
    if a == "import":
        try:
            text = Path(args.text_file).read_text() if args.text_file else extract_text(args.file)
        except ExtractionError as e:
            out({"error": str(e)})
            return 2
        ext = parse_resume_text(text, source_file=str(Path(args.file).expanduser().resolve()) if args.file else None)
        prof = P.from_extraction(ext, args.candidate)
        P.save(store, prof)
        out({"candidate_id": prof["candidate_id"], "sections_found": ext["sections_found"],
             "needs_confirmation": P.pending_confirmations(prof), "validation": P.validate(prof),
             "next": "Show the profile to the candidate (`profile show`), apply corrections (`profile set`), then `profile confirm`."})
    elif a == "show":
        prof = _profile(store, args)
        if args.json:
            out(prof)
        else:
            out(render_profile(prof), as_json=False)
    elif a == "set":
        prof = _profile(store, args)
        P.set_value(prof, args.path, _json_arg(args.value), args.provenance)
        v = P.validate(prof)
        if not v["valid"]:
            out(v)
            return 2
        P.save(store, prof)
        out({"updated": args.path, "validation": v})
    elif a == "confirm":
        prof = _profile(store, args)
        paths = P.pending_confirmations(prof) if args.path == "all" else [args.path]
        n = sum(P.confirm(prof, p) for p in paths)
        P.save(store, prof)
        out({"confirmed_values": n, "paths": paths})
    elif a == "validate":
        out(P.validate(_profile(store, args)))
    elif a == "view":
        out(P.view_for(_profile(store, args), args.role))
    elif a == "delete":
        if not args.yes:
            out({"error": "refusing to delete without --yes (this removes the profile, answer bank, documents and applications)"})
            return 2
        cid = _profile(store, args)["candidate_id"]
        store.delete("profiles", cid)
        store.delete("answer_banks", cid)
        for app in Applications(store).all(cid):
            store.delete("applications", app["application_id"])
        docs = store.home / "documents" / cid
        if docs.exists():
            shutil.rmtree(docs)
        store.audit("profile.deleted", candidate_id=cid)
        out({"deleted": cid})


def render_profile(prof: dict) -> str:
    badge = {"verified": "✅", "user_provided": "📝", "ai_extracted": "🤖 confirm", "inferred": "❓ inferred"}
    lines = [f"# Candidate profile `{prof['candidate_id']}`", ""]
    for section in ("personal", "professional"):
        lines.append(f"## {section.title()}")
        for k, v in prof[section].items():
            items = v if isinstance(v, list) else [v]
            items = [x for x in items if x]
            if not items:
                lines.append(f"- **{k}**: _unknown_")
                continue
            for x in items:
                val = str(x["value"]).replace("\n", " ")[:160]
                lines.append(f"- **{k}**: {val}  ({badge.get(x['provenance'], x['provenance'])})")
        lines.append("")
    lines.append("## Preferences")
    lines.append("```json\n" + json.dumps(prof["preferences"], indent=2) + "\n```")
    lines.append("## Matching weights")
    lines.append(", ".join(f"{k} {v}%" for k, v in prof["matching"]["weights"].items()))
    return "\n".join(lines)


def cmd_answers(store, args):
    bank = AnswerBank(store, _profile(store, args)["candidate_id"])
    a = args.action
    if a == "list":
        out(bank.all())
    elif a == "lookup":
        out(bank.lookup(args.question) or {"found": False, "action": "ask the candidate, then `answers add`"})
    elif a == "add":
        try:
            out(bank.record(args.question, _json_arg(args.answer), args.type, source=args.source,
                            options=args.options.split("|") if args.options else None))
        except ValueError as e:
            out({"error": str(e)})
            return 2
    elif a == "verify":
        out(bank.verify(args.id))
    elif a == "edit":
        out(bank.edit(args.id, _json_arg(args.answer)))
    elif a == "delete":
        out({"deleted": bank.delete(args.id)})
    elif a == "resolve":
        qs = json.loads(Path(args.questions_file).read_text())
        res = bank.resolve(qs)
        if args.app:
            Applications(store).set_answers(args.app, res["answered"], res["missing"])
        out(res)


def cmd_run(store, args):
    orch = Orchestrator(store)
    a = args.action
    if a == "create":
        prof = _profile(store, args)
        req = {"queries": args.query or [], "scale": args.scale, "target_jobs": args.target_jobs,
               "concurrency": args.concurrency, "refresh": args.refresh}
        if args.sources:
            req["sources"] = args.sources.split(",")
        if args.agent_sources is not None:
            req["agent_sources"] = [s for s in args.agent_sources.split(",") if s]
        if args.companies:
            req["companies"] = args.companies.split(",")
        if args.ats:
            req["ats_boards"] = []
            for spec in args.ats:
                kind, slug, *name = spec.split(":")
                key = {"greenhouse": "board", "lever": "company_slug", "ashby": "org"}[kind]
                req["ats_boards"].append({"type": kind, key: slug, "company": name[0] if name else slug})
        run = orch.create_run(prof, req, args.mode)
        out({**orch.progress(run["run_id"]), "tasks_planned": [
            {"task_id": t["task_id"], "kind": t["kind"], "role": t["role"], "objective": t["objective"], "status": t["status"]}
            for t in run["tasks"].values()]})
    elif a == "adapters":
        out(orch.run_adapter_tasks(args.run, args.workers))
    elif a == "claim":
        out(orch.claim_agent_tasks(args.run, args.n))
    elif a == "progress":
        out(orch.progress(args.run))
    elif a == "cancel":
        orch.cancel(args.run)
        out(orch.progress(args.run))


def cmd_ingest(store, args):
    data = json.loads(Path(args.file).read_text())
    raws = data["jobs"] if isinstance(data, dict) else data
    try:
        out(Orchestrator(store).ingest_results(args.run, args.task, raws))
    except (LookupError, RuntimeError) as e:
        out({"error": str(e)})
        return 2


def cmd_fail(store, args):
    out(Orchestrator(store).fail_task(args.run, args.task, args.error, retryable=not args.no_retry))


def cmd_evaluate(store, args):
    prof = _profile(store, args)
    orch, db = Orchestrator(store), JobDB(store)
    run = orch.load(args.run)
    jobs = [j for j in (db.get(i) for i in run["job_ids"]) if j]
    if args.verify:
        from .sources import http_status
        for j in jobs[: args.verify_limit]:
            j["verification"] = verify_job(j, http_status)
            j["last_checked"] = j["verification"]["checked_at"]
            db.save(j)
    else:
        for j in jobs:  # fraud heuristics are offline and always run
            if j["verification"]["status"] == "unverified":
                j["verification"] = verify_job(j, None)
                db.save(j)
    ranked = rank(prof, jobs, top=args.top)
    for r in ranked:
        j = db.get(r["job_id"])
        j["match"] = {k: r[k] for k in ("overall", "components", "passes_hard_filters", "hard_filter_failures")}
        if j["status"] == "discovered":
            j["status"] = "matched"
        db.save(j)
    run["ranking"] = [r["job_id"] for r in ranked]
    store.write("runs", run["run_id"], run)
    if args.json:
        out(ranked)
    else:
        out(render_dashboard(ranked, db), as_json=False)


def render_dashboard(ranked: list[dict], db: JobDB) -> str:
    vs = {"verified": "✅ verified", "partially_verified": "🟡 partial", "unverified": "⚪ unverified",
          "expired": "⛔ expired", "suspicious": "🚩 suspicious"}
    lines = [f"# {PRODUCT} — ranked opportunities", f"_{DISCLAIMER}_", ""]
    for i, r in enumerate(ranked, 1):
        j = db.get(r["job_id"])
        sal = j.get("salary")
        sal_s = (f"{sal['min']:,.0f}–{sal['max']:,.0f} {sal.get('currency') or '?'}/{sal.get('period') or '?'}"
                 + (" (uncertain)" if sal.get("uncertain") else "")) if sal else "not disclosed"
        hf = "✅ passes" if r["passes_hard_filters"] else "❌ " + "; ".join(f["detail"] for f in r["hard_filter_failures"])
        lines += [
            f"## {i}. {j['title']} — {j.get('company') or 'unknown company'}  ·  **{r['overall']}%**",
            f"- **Job ID**: `{j['job_id']}`  ·  **Status**: {vs.get(r['verification_status'], r['verification_status'])}",
            f"- **Salary**: {sal_s}  ·  **Location**: {j.get('location') or 'unknown'}  ·  **Arrangement**: {j.get('work_arrangement') or 'unknown'}"
            f"  ·  **Type**: {j.get('employment_type') or 'unknown'}",
            f"- **Hours / TZ**: {j.get('working_hours') or 'unknown'} / {j.get('timezone') or 'unknown'}"
            f"  ·  **Experience**: {str(j.get('experience_years_min')) + '+ yrs' if j.get('experience_years_min') is not None else 'unknown'}"
            f"  ·  **Deadline**: {j.get('deadline') or 'none stated'}",
            f"- **Key skills**: {', '.join((j.get('required_skills') or [])[:8]) or 'unknown'}",
            f"- **Hard filters**: {hf}",
            f"- **Scores**: " + ", ".join(f"{k} {v}" for k, v in r["components"].items()),
            f"- **Why it matches**: {'; '.join(r['reasons_match']) or '—'}",
            f"- **Concerns**: {'; '.join(r['concerns']) or '—'}",
            f"- **Unknown**: {', '.join(r['unknowns']) or '—'}",
            f"- **Source**: {j.get('url')}" + (f"  (+{len(j['sources_seen']) - 1} duplicate listings merged)" if len(j["sources_seen"]) > 1 else ""),
            "",
        ]
    lines.append("Reply with: approve <job ids> · reject <ids> · save <ids> · details <id> · change preferences · more jobs")
    return "\n".join(lines)


def cmd_jobs(store, args):
    db = JobDB(store)
    if args.action == "show":
        out(db.get(args.job) or {"error": "not found"})
    elif args.action == "list":
        out([{k: j.get(k) for k in ("job_id", "title", "company", "status", "url")} | {"verification": j["verification"]["status"]}
             for j in db.all()])
    elif args.action == "verify":
        from .sources import http_status
        j = db.get(args.job)
        j["verification"] = verify_job(j, http_status)
        j["last_checked"] = j["verification"]["checked_at"]
        db.save(j)
        out(j["verification"])


def cmd_decide(store, args):
    prof, db, apps = _profile(store, args), JobDB(store), Applications(store)
    results = []
    for job_id in args.job:
        job = db.get(job_id)
        if not job:
            results.append({"job_id": job_id, "error": "not found"})
            continue
        app = apps.ensure(prof["candidate_id"], job, score_job(prof, job))
        try:
            app = apps.decide(app["application_id"], job, args.decision)
            results.append({"job_id": job_id, "application_id": app["application_id"], "status": app["status"]})
        except TransitionError as e:
            results.append({"job_id": job_id, "application_id": app["application_id"], "error": str(e)})
    out(results)


def cmd_prepare(store, args):
    prof, db, apps = _profile(store, args), JobDB(store), Applications(store)
    app = apps.get(args.app)
    job = db.get(app["job_id"])
    ready, why = is_application_ready(job)
    try:
        apps.start_preparing(args.app, job, args.mode)
    except ApprovalError as e:
        out({"error": str(e)})
        return 2
    resume_md = tailor_resume(prof, job, include_unconfirmed=args.include_unconfirmed)
    path = save_document(store, prof["candidate_id"], job["job_id"], "resume", resume_md)
    apps.attach_document(args.app, "resume", str(path), resume_md)
    pack = fact_pack(prof, job, include_unconfirmed=args.include_unconfirmed)
    pack_path = save_document(store, prof["candidate_id"], job["job_id"], "fact-pack", json.dumps(pack, indent=2), "json")
    out({"application_id": args.app, "verification": why, "verified_ready": ready,
         "tailored_resume": str(path), "fact_pack": str(pack_path),
         "next": ["cover-letter agent writes from fact_pack only → `doc attach --kind cover_letter`",
                  "application-assistant resolves form questions → `answers resolve --app`",
                  "quality-reviewer → `review --app`"]})


def cmd_doc(store, args):
    prof, apps = _profile(store, args), Applications(store)
    app = apps.get(args.app)
    job = JobDB(store).get(app["job_id"])
    content = Path(args.file).read_text()
    if args.action == "check":
        out(check_claims(content, prof, job, args.include_unconfirmed))
    elif args.action == "attach":
        res = check_claims(content, prof, job, args.include_unconfirmed)
        path = save_document(store, prof["candidate_id"], job["job_id"], args.kind, content, Path(args.file).suffix.lstrip(".") or "md")
        apps.attach_document(args.app, args.kind, str(path), content)
        out({"attached": str(path), "claim_check": res})


def cmd_review(store, args):
    prof, apps, db = _profile(store, args), Applications(store), JobDB(store)
    app = apps.get(args.app)
    job = db.get(app["job_id"])
    issues = []
    ok, why = is_application_ready(job)
    if not ok:
        issues.append(why)
    try:
        apps.check_job_approval(app, job)
    except ApprovalError as e:
        issues.append(str(e))
    if "resume" not in app["documents"]:
        issues.append("no tailored resume attached")
    for kind, d in app["documents"].items():
        res = check_claims(Path(d["path"]).read_text(), prof, job, args.include_unconfirmed)
        issues += [f"{kind}: {i['type']} — {i['claim']} ({i['detail']})" for i in res["issues"]
                   if i["type"] != "generic_phrase" or args.strict]
    if app["missing_fields"]:
        issues.append(f"missing answers: {[m['question'] for m in app['missing_fields']]}")
    sens = [a for a in app["answers_used"] if a.get("question") and any(
        k in a["question"].lower() for k in ("salary", "notice", "available", "authori", "visa", "relocat"))]
    passed = not issues
    apps.record_quality_review(args.app, passed, issues)
    out({"passed": passed, "issues": issues,
         "confirm_with_user": [f"{a['question']} → {a['answer']}" for a in sens]})


def cmd_submission(store, args):
    apps, db = Applications(store), JobDB(store)
    app = apps.get(args.app)
    job = db.get(app["job_id"])
    try:
        if args.action == "request":
            out(apps.request_submission_approval(args.app, job))
        elif args.action == "approve":
            out(apps.approve_submission(args.app, args.package_hash, batch_id=args.batch))
        elif args.action == "check":
            ok, reasons = apps.can_submit(app, job, args.mode)
            out({"can_submit": ok, "reasons": reasons})
        elif args.action == "begin":
            out(apps.begin_submission(args.app, job, args.mode))
        elif args.action == "record":
            out(apps.record_submission(args.app, args.attempt, args.type, args.evidence))
        elif args.action == "confirm":
            out(apps.confirm_unconfirmed(args.app, args.type, args.evidence))
    except (ApprovalError, TransitionError) as e:
        out({"blocked": True, "reason": str(e)})
        return 3


def cmd_track(store, args):
    apps = Applications(store)
    if args.action == "list":
        rows = apps.all()
        out([{k: a.get(k) for k in ("application_id", "company", "position", "status", "follow_up_date", "application_url")} for a in rows])
    elif args.action == "update":
        try:
            out(apps.update_status(args.app, args.status, args.note, args.follow_up,
                                   json.loads(args.recruiter) if args.recruiter else None))
        except TransitionError as e:
            out({"error": str(e)})
            return 2
    elif args.action == "followups":
        out([{k: a.get(k) for k in ("application_id", "company", "position", "status", "follow_up_date")} for a in apps.due_follow_ups()])
    elif args.action == "show":
        out(apps.get(args.app))


# ------------------------------------------------------------------ parser

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="jovent", description=f"{PRODUCT} — {TAGLINE}")
    p.add_argument("--home", help="data directory (default $JOVENT_HOME or ~/.jovent-swarm)")
    p.add_argument("--candidate", help="candidate id (optional when only one profile exists)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="check environment and integrations")

    st = sub.add_parser("start", help="first run: resume + 5 answers -> profile + swarm search, in one step")
    st.add_argument("--resume", help="resume file (PDF, DOCX, TXT, MD)")
    st.add_argument("--resume-text-file", help="resume text the agent already extracted")
    st.add_argument("--jobs", default="", help="job roles, comma separated; add 'or whatever fits my resume' to include resume-based roles")
    st.add_argument("--work", default="any", help="remote, hybrid, onsite (any mix) or any")
    st.add_argument("--pay", default="skip", help="pay range or minimum, e.g. '1-5k USD', '3000 USD per month', or skip")
    st.add_argument("--countries", default="anywhere", help="countries/regions, comma separated, or anywhere")
    st.add_argument("--scale", choices=list(SCALES))
    st.add_argument("--count", default="30", help="how many jobs to find, e.g. 50 or 100 (default 30)")
    st.add_argument("--refresh", action="store_true")
    st.add_argument("--no-search", action="store_true", help="only build the profile")

    pr = sub.add_parser("profile", help="candidate profile")
    pr.add_argument("action", choices=["import", "show", "set", "confirm", "validate", "view", "delete"])
    pr.add_argument("file", nargs="?")
    pr.add_argument("--text-file", help="pre-extracted resume text (e.g. when the host read a PDF)")
    pr.add_argument("--path")
    pr.add_argument("--value")
    pr.add_argument("--provenance", default="user_provided", choices=P.PROVENANCE)
    pr.add_argument("--role", default="job-discovery")
    pr.add_argument("--json", action="store_true")
    pr.add_argument("--yes", action="store_true")

    an = sub.add_parser("answers", help="answer bank / knowledge base")
    an.add_argument("action", choices=["list", "lookup", "add", "verify", "edit", "delete", "resolve"])
    an.add_argument("--question")
    an.add_argument("--answer")
    an.add_argument("--type", default="text")
    an.add_argument("--options", help="pipe-separated options for choice types")
    an.add_argument("--source", default="user")
    an.add_argument("--id")
    an.add_argument("--questions-file")
    an.add_argument("--app")

    rn = sub.add_parser("run", help="swarm runs")
    rn.add_argument("action", choices=["create", "adapters", "claim", "progress", "cancel"])
    rn.add_argument("--run")
    rn.add_argument("--mode", default="discover", choices=MODES)
    rn.add_argument("--query", action="append")
    rn.add_argument("--scale", choices=list(SCALES))
    rn.add_argument("--target-jobs", type=int, default=30)
    rn.add_argument("--concurrency", type=int)
    rn.add_argument("--sources", help="comma list of adapter sources")
    rn.add_argument("--agent-sources", help="comma list of agent sources ('' for none)")
    rn.add_argument("--companies", help="comma list of companies to research")
    rn.add_argument("--ats", action="append", help="greenhouse:<board>[:Name] | lever:<slug>[:Name] | ashby:<org>[:Name]")
    rn.add_argument("--refresh", action="store_true", help="ignore cached task results")
    rn.add_argument("--workers", type=int)
    rn.add_argument("--n", type=int)

    ig = sub.add_parser("ingest", help="agent worker reports results")
    ig.add_argument("--run", required=True)
    ig.add_argument("--task", required=True)
    ig.add_argument("--file", required=True)

    fl = sub.add_parser("fail", help="agent worker reports failure")
    fl.add_argument("--run", required=True)
    fl.add_argument("--task", required=True)
    fl.add_argument("--error", required=True)
    fl.add_argument("--no-retry", action="store_true")

    ev = sub.add_parser("evaluate", help="verify, score and rank a run's jobs")
    ev.add_argument("--run", required=True)
    ev.add_argument("--top", type=int, default=15)
    ev.add_argument("--verify", action="store_true", help="fetch each listing to check it is live")
    ev.add_argument("--verify-limit", type=int, default=30)
    ev.add_argument("--json", action="store_true")

    jb = sub.add_parser("jobs", help="job database")
    jb.add_argument("action", choices=["show", "list", "verify"])
    jb.add_argument("--job")

    dc = sub.add_parser("decide", help="approve / save / reject jobs")
    dc.add_argument("decision", choices=["approve", "save", "reject"])
    dc.add_argument("--job", action="append", required=True)

    pp = sub.add_parser("prepare", help="start preparing an approved application")
    pp.add_argument("--app", required=True)
    pp.add_argument("--mode", default="prepare", choices=["prepare", "apply"])
    pp.add_argument("--include-unconfirmed", action="store_true")

    do = sub.add_parser("doc", help="check or attach generated documents")
    do.add_argument("action", choices=["check", "attach"])
    do.add_argument("--app", required=True)
    do.add_argument("--file", required=True)
    do.add_argument("--kind", default="cover_letter")
    do.add_argument("--include-unconfirmed", action="store_true")

    rv = sub.add_parser("review", help="final quality review of an application package")
    rv.add_argument("--app", required=True)
    rv.add_argument("--strict", action="store_true")
    rv.add_argument("--include-unconfirmed", action="store_true")

    sb = sub.add_parser("submission", help="approval-gated submission")
    sb.add_argument("action", choices=["request", "approve", "check", "begin", "record", "confirm"])
    sb.add_argument("--app", required=True)
    sb.add_argument("--package-hash")
    sb.add_argument("--batch")
    sb.add_argument("--mode", default="discover", choices=MODES)
    sb.add_argument("--attempt")
    sb.add_argument("--type")
    sb.add_argument("--evidence")

    tr = sub.add_parser("track", help="application tracking")
    tr.add_argument("action", choices=["list", "update", "followups", "show"])
    tr.add_argument("--app")
    tr.add_argument("--status")
    tr.add_argument("--note")
    tr.add_argument("--follow-up")
    tr.add_argument("--recruiter", help="JSON object")
    return p


HANDLERS = {"start": cmd_start, "doctor": cmd_doctor, "profile": cmd_profile, "answers": cmd_answers, "run": cmd_run, "ingest": cmd_ingest,
            "fail": cmd_fail, "evaluate": cmd_evaluate, "jobs": cmd_jobs, "decide": cmd_decide, "prepare": cmd_prepare,
            "doc": cmd_doc, "review": cmd_review, "submission": cmd_submission, "track": cmd_track}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    store = Store(args.home)
    try:
        return HANDLERS[args.cmd](store, args) or 0
    except LookupError as e:
        out({"error": str(e)})
        return 2


if __name__ == "__main__":
    sys.exit(main())
