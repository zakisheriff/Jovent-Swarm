#!/usr/bin/env bash
# Register Jovent Swarm with Claude Code and/or Codex by symlinking this skill folder.
# Usage: bash scripts/install.sh [claude|codex|all]   (default: all)
set -euo pipefail
SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"
target="${1:-all}"
link() {
  local dest="$1/jovent-swarm"
  mkdir -p "$1"
  if [ -e "$dest" ] && [ ! -L "$dest" ]; then
    echo "skip: $dest exists and is not a symlink"; return
  fi
  ln -sfn "$SKILL_DIR" "$dest"
  echo "linked: $dest -> $SKILL_DIR"
}
case "$target" in
  claude) link "$HOME/.claude/skills" ;;
  codex)  link "$HOME/.codex/skills" ;;
  all)    link "$HOME/.claude/skills"; link "$HOME/.codex/skills" ;;
  *) echo "usage: install.sh [claude|codex|all]"; exit 1 ;;
esac
python3 "$SKILL_DIR/scripts/jovent.py" doctor >/dev/null && echo "doctor: ok"
