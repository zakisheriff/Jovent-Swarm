# AGENTS.md — Jovent Swarm

## Mandatory repository rules (must always be followed)

### 1. Push to GitHub after every change
Remote: `https://github.com/zakisheriff/Jovent-Swarm.git` (branch `main`).

First-time setup (already done once):

```bash
git remote add origin https://github.com/zakisheriff/Jovent-Swarm.git
git branch -M main
git push -u origin main
```

After **every** change: stage, commit, and `git push`.

### 2. Commit messages
- Use Conventional Commit prefixes: `feat:`, `fix:`, `style:`, `docs:`, `refactor:`, `test:`, `chore:`.
- Short imperative subject, e.g. `feat: add salary normalisation to matching engine`.
- **Never** add a `Co-Authored-By` trailer or any AI/Claude/Codex attribution. No co-author at all.

### 3. README format
Every README for an app built in this repo must follow this exact *format* (structure, section order,
emoji headings, centered header block, badges, live-demo button, quote block, `---` separators,
support block and footer). Only the content changes to describe the actual project.

Section order:

1. `# <div align="center">Project Name</div>`
2. Centered `<strong>` one-line tagline
3. Centered shields.io badges (`style=for-the-badge`) for the stack + License
4. Centered large "View Live Demo" / primary-link badge button, then a bold "Visit" link
5. Blockquote: a bold quoted motto + 2-line pitch
6. `## 🌟 Vision` (bulleted, bold lead-ins)
7. `## ✨ Why <Project>?`
8. 2–4 feature sections with emoji headings, each a list of **Bold title** + indented description line
9. `## 📁 Project Structure` (annotated tree in a code block)
10. `## 🚀 Quick Start` (Prerequisites, numbered `### 1.` steps with code blocks)
11. `## 🎯 Key Features` (✅ checklist grouped by audience)
12. `## 🔧 Tech Stack`
13. Data/schema section (e.g. `## 📊 ...`)
14. `## 🔒 Security Features` (✅ checklist)
15. `## 📜 API / Command Documentation`
16. `## 🌐 Deployment` / Installation
17. `## 🤝 Contributing`
18. `## 📄 License`
19. `## ☕️ Support the Project` with the Buy Me a Coffee button (https://buymeacoffee.com/theoneatom)
20. Footer: `Made by <strong>Zaki Sheriff</strong>` + italic closing line

Reference template: the One Learn README (kept in the original request); see the root `README.md`
of this repo for a filled-in example.

## Project notes
- The skill lives in `jovent-swarm/`. Engine: `jovent-swarm/scripts/jovent/` (Python 3.10+, stdlib only).
- Run tests: `python3 -m unittest discover -s jovent-swarm/tests -v`
- Only the skill belongs in git. Never commit screenshots, images or other files dropped into the folder.
- Candidate data is stored outside the repo in `$JOVENT_HOME` (default `~/.jovent-swarm`). Never commit it.
