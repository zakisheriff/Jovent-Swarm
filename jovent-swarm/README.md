# Jovent Swarm (skill folder)

Full documentation: the repository [README](../README.md). Entry point for agents: [SKILL.md](SKILL.md).

```bash
bash scripts/install.sh all                              # register for Claude Code + Codex
python3 scripts/jovent.py doctor                         # environment check
python3 -m unittest discover -s tests -v                 # 78 mocked tests, no network
```

Invoke with `/jovent-swarm` (Claude Code) or `$jovent-swarm` (Codex), or just ask for jobs.
