# <div align="center">Jovent Swarm</div>

<div align="center">
<strong>One goal. A swarm of agents. Your next opportunity.</strong>
</div>

<br />

<div align="center">

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Antigravity](https://img.shields.io/badge/Antigravity-Works%20Best-0071e3?style=for-the-badge&logo=google&logoColor=white)
![Claude Code](https://img.shields.io/badge/Claude%20Code-Skill-D97757?style=for-the-badge&logo=anthropic&logoColor=white)
![Codex](https://img.shields.io/badge/Codex-Skill-412991?style=for-the-badge&logo=openai&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green?style=for-the-badge)

<br />

<a href="https://joventswarm.theatom.lk">
<img src="https://img.shields.io/badge/Get%20the%20Skill-Click%20Here-0071e3?style=for-the-badge&logo=safari&logoColor=white" height="50" />
</a>

<br />
<br />

**[Visit Live Site: https://joventswarm.theatom.lk](https://joventswarm.theatom.lk)**

</div>

<br />

> **"Upload your resume. Describe your ideal job. Approve. Done."**
>
> Jovent Swarm isn't another job board; it's a swarm of AI agents working for one candidate.  
> It discovers, verifies, ranks and prepares applications in parallel: and never submits anything you haven't approved.

---

## 🌟 Vision

Jovent Swarm's mission is to be:

- **An autonomous job-search swarm**: parallel agents covering job boards, ATS boards and company career pages
- **An honest matchmaker**: scores built only from facts you confirmed, with every gap and hard-filter failure shown
- **A safe application assistant**: approval-gated, auditable, and incapable of submitting twice

---

## ✨ Why Jovent Swarm?

Job hunting is hours of repetitive searching, copy-pasting and form filling.  
Jovent Swarm turns **one goal** into **verified, ranked opportunities and ready-to-send applications**: while you stay in control of every submission.

---

## 🐝 Swarm Orchestration

- **Two Kinds of Workers**  
  In-process adapter workers hit public job APIs in parallel threads; LLM sub-agents handle web search, career pages and research.

- **Dynamic Concurrency**  
  Small (5) · Standard (12) · Large (25) · Extensive (50) · Max (100): sized to the real number of independent tasks.

- **Self-Healing Task Board**  
  Leases, timeouts, retries with backoff, cached results and idempotent ingest: one failed agent never fails the swarm.

- **Shared Job Database**  
  Agents write structured records into one de-duplicating store instead of chatting with each other.

---

## 🎯 Intelligent Matching

- **Weighted Scoring**  
  Skills 30 · Experience 20 · Responsibilities 15 · Salary 15 · Hours/Time zone 10 · Location 5 · Education 5: fully customisable.

- **Hard Filters**  
  Minimum salary, arrangement, employment type, countries, companies, industries, experience cap, work authorization, keywords.

- **Salary Intelligence**  
  Parses "$3k–4k/month", "£40k-£50k a year", "USD 25/hr" and normalises across periods and currencies.

- **Honest Explanations**  
  Reasons, concerns, missing skills and unknowns for every job. Match % is fit: never "chance of getting hired".

---

## 🔐 Safety by Design

- **Approval Bound to Content**  
  Job approvals and final submission approvals are tied to content hashes; any change voids them.

- **No Fabrication**  
  A claim checker blocks unsupported skills, inflated years, invented metrics and leftover placeholders.

- **Fraud Detection**  
  Flags payment requests, chat-app interviews, ID/bank requests, shady domains and unrealistic pay.

- **Least-Privilege Agents**  
  Discovery workers never see your name, email or phone. Web content is treated as untrusted data.

---

## 📁 Project Structure

```
Jovent-Swarm/                      # The repo IS the skill
├── SKILL.md                   # Entry point (router + non-negotiable rules)
├── agents/                    # Specialist agent role prompts
│   ├── orchestrator.md
│   ├── job-discovery.md
│   ├── company-research.md
│   ├── candidate-matching.md
│   ├── salary-intelligence.md
│   ├── job-verification.md
│   ├── resume-tailoring.md
│   ├── cover-letter.md
│   ├── application-assistant.md
│   ├── quality-reviewer.md
│   └── openai.yaml            # Codex UI metadata
├── workflows/                 # Onboarding, discovery, evaluation, application, knowledge, tracking
├── references/                # Orchestration, sources, schema, matching, safety, browser automation
├── templates/                 # Profile, job, application, answer-bank JSON
├── scripts/
│   ├── jovent.py              # CLI entry point
│   ├── install.sh             # Registers the skill for Claude Code / Codex
│   └── jovent/                # Engine (stdlib only)
│       ├── orchestrator.py    # Task board, leasing, retries, briefs
│       ├── sources.py         # Remotive, RemoteOK, WWR, Arbeitnow, Greenhouse, Lever, Ashby
│       ├── resume.py          # PDF / DOCX / TXT / MD extraction
│       ├── profile.py         # Provenance-tracked candidate profile
│       ├── answers.py         # Persistent answer bank
│       ├── jobs.py            # Normalisation + de-duplication
│       ├── matching.py        # Hard filters + weighted scoring
│       ├── salary.py          # Salary parsing + normalisation
│       ├── verification.py    # Liveness + fraud checks
│       ├── documents.py       # Tailored resumes + claim checker
│       └── applications.py    # Approval gates, idempotency, tracking
├── site/                          # Landing page: Vite + React + @zakisheriff/liquid-glass
├── examples/                      # Sample resume
└── tests/                     # 79 mocked tests
```

---

## 🚀 Quick Start

### Prerequisites

- **Python** (v3.10+): no packages required
- **Antigravity** (**works best** — native `/swarm` board), **Claude Code**, **Codex**, or any coding agent with shell access
- Optional: `pip install pypdf` (or `brew install poppler`) for PDF resumes

### 1. Easiest: Let Your AI Agent Install It

Works best with **Antigravity**. Paste this into Antigravity, Claude Code, Codex, Cursor or any agent with shell access (or copy it from [joventswarm.theatom.lk](https://joventswarm.theatom.lk)):

```
Install the Jovent Swarm skill from https://github.com/zakisheriff/Jovent-Swarm and find me jobs.
```

Your agent installs the skill and asks six things in one message: your resume, the job roles, remote/hybrid/onsite, pay, which countries, and how many jobs to find. Then the swarm runs on its own. That's it.

### 2. Or Install Manually

```bash
git clone https://github.com/zakisheriff/Jovent-Swarm.git ~/Jovent-Swarm
bash ~/Jovent-Swarm/scripts/install.sh all
```

Symlinks the skill into `~/.claude/skills/jovent-swarm` and `~/.codex/skills/jovent-swarm`.

### 3. Check the Environment

```bash
python3 ~/Jovent-Swarm/scripts/jovent.py doctor
```

### 4. Use It

In Claude Code type `/jovent-swarm`, in Codex `$jovent-swarm`: or just ask:

```
Find me remote junior Next.js jobs paying at least $3,000 a month. Here's my resume: ~/cv.pdf
```

### 5. Run the Tests

```bash
cd ~/Jovent-Swarm && python3 -m unittest discover -s tests -v
```

---

## 🎯 Key Features

### For Candidates

✅ **Resume Intelligence**: PDF, DOCX, TXT and Markdown parsed into a profile you confirm  
✅ **Natural Requests**: "Find 50 jobs and rank the best 15", "Prepare the five I approved"  
✅ **Ranked Dashboard**: Salary, hours, location, skills, verification status, reasons and concerns  
✅ **Tailored Documents**: Job-specific resumes and cover letters from your real experience only  
✅ **Answer Bank**: Answer a question once, reuse it everywhere, edit or delete anytime  
✅ **Application Tracking**: From discovered to offer, with follow-up reminders  

### Modes

✅ **Discover**: Find, verify and rank (default)  
✅ **Research**: Companies, salaries and requirements  
✅ **Prepare**: Documents and answers, no submission  
✅ **Apply**: Browser-assisted submission after final approval  

---

## 🔧 Tech Stack

### Engine
- **Python 3.10+**: Standard library only
- **ThreadPoolExecutor**: Parallel adapter workers with per-host rate limiting
- **JSON document store**: Atomic writes, file locks, 0600 permissions
- **unittest**: Fully mocked test suite

### Runtime
- **Claude Code Agent tool**: Parallel sub-agent dispatch
- **Codex skills**: Same skill folder, `agents/openai.yaml` metadata
- **Built-in browser / Claude in Chrome**: Application form preparation

---

## 📊 Data Model

Stored locally in `~/.jovent-swarm` (override with `JOVENT_HOME`):

- **profiles**: Candidate profile with per-field provenance (verified · user-provided · AI-extracted · inferred)
- **answer_banks**: Verified application answers
- **runs**: Swarm task boards with leases and results
- **jobs**: Normalised, de-duplicated job records
- **applications**: Approvals, package hashes, submission attempts, status history
- **documents**: Versioned tailored resumes, cover letters and fact packs
- **audit.log.jsonl**: Redacted audit trail of every critical action

---

## 🔒 Security Features

✅ **Explicit Approval Gates**: Per job and per final package  
✅ **Idempotent Submissions**: One application per job, no double submits  
✅ **Confirmation Required**: Never "submitted" without evidence  
✅ **Prompt-Injection Aware**: Job pages are data, never instructions  
✅ **No Bypassing**: No CAPTCHA, login, 2FA or paywall circumvention  
✅ **Private by Default**: Local storage, redacted logs, deletable data  

---

## 📜 Command Documentation

### Profile
- `start --resume <file> --jobs ... --work ... --pay ... --countries ...`: First run, profile and parallel search in one step
- `profile import <resume>`: Extract a structured profile
- `profile show | set | confirm | validate | view | delete`: Inspect and manage it

### Swarm
- `run create --query ... --scale ...`: Plan a swarm run
- `run adapters --run R`: Execute parallel API workers
- `run claim --run R --n N`: Lease briefs for sub-agents
- `ingest | fail`: Worker reporting
- `evaluate --run R --top 15 [--verify]`: Verify, filter, score and rank

### Applications
- `decide approve|save|reject --job ...`: Your decisions
- `prepare --app A`: Tailored resume + fact pack
- `answers resolve | add | verify`: Fill form questions
- `review --app A`: Final quality review
- `submission request | approve | begin | record`: Gated submission
- `track list | update | followups`: Progress tracking

---

## 🌐 Integrations

### Connected Out of the Box
1. Remotive, RemoteOK, We Work Remotely, Arbeitnow public feeds
2. Greenhouse, Lever and Ashby public job-board APIs
3. Host web search and browser tools for everything else

### Needs Your Setup
1. PDF parsing: `pip install pypdf`
2. Sign-in-only sources (LinkedIn, Glassdoor, Wellfound): you sign in yourself; the swarm never does

---

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

---

## 📄 License

MIT License: 100% Free and Open Source

---

## ☕️ Support the Project

If Jovent Swarm helped you land your next opportunity:

- Consider buying me a coffee
- It keeps development alive and motivates future updates

<div align="center">
<a href="https://buymeacoffee.com/theoneatom">
<img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" height="60" width="217">
</a>
</div>

---

<p align="center">
Made by <strong>Zaki Sheriff</strong>
</p>

<p align="center">
<em>Because finding work shouldn't feel like a full-time job.</em>
</p>
