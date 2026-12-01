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
Every app README must use the exact One Learn README *format* described in
[`docs/README_FORMAT.md`](docs/README_FORMAT.md) (structure only; content is project-specific).

## Project notes
- The skill lives in `jovent-swarm/`. Engine: `jovent-swarm/scripts/jovent/` (Python 3.10+, stdlib only).
- Run tests: `python3 -m unittest discover -s jovent-swarm/tests -v`
- Candidate data is stored outside the repo in `$JOVENT_HOME` (default `~/.jovent-swarm`). Never commit it.
