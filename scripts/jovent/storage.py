"""Persistent local storage: atomic JSON documents + an append-only, redacted audit log.

All candidate data lives under ``$JOVENT_HOME`` (default ``~/.jovent-swarm``) with 0700/0600
permissions. Nothing here talks to the network.
"""

from __future__ import annotations

import contextlib
import datetime as _dt
import fcntl
import hashlib
import json
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any, Iterator

SENSITIVE_KEYS = re.compile(r"(pass(word)?|secret|token|api[_-]?key|authorization|cookie|ssn|otp|cvv|card)", re.I)


def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def stable_hash(obj: Any, length: int = 16) -> str:
    data = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode()
    return hashlib.sha256(data).hexdigest()[:length]


def redact(obj: Any) -> Any:
    """Recursively mask values whose key looks like a credential."""
    if isinstance(obj, dict):
        return {k: ("***" if SENSITIVE_KEYS.search(str(k)) else redact(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    return obj


class Store:
    """A tiny document store. Collections are directories, documents are JSON files."""

    def __init__(self, home: str | os.PathLike | None = None):
        self.home = Path(home or os.environ.get("JOVENT_HOME") or Path.home() / ".jovent-swarm").expanduser()
        self.home.mkdir(parents=True, exist_ok=True)
        with contextlib.suppress(OSError):
            os.chmod(self.home, 0o700)

    # ---- paths -------------------------------------------------------
    def path(self, collection: str, key: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", key) or key.startswith("."):
            raise ValueError(f"unsafe document key: {key!r}")
        d = self.home / collection
        d.mkdir(parents=True, exist_ok=True)
        return d / f"{key}.json"

    # ---- documents ---------------------------------------------------
    def read(self, collection: str, key: str, default: Any = None) -> Any:
        p = self.path(collection, key)
        if not p.exists():
            return default
        with p.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    def write(self, collection: str, key: str, value: Any) -> Path:
        p = self.path(collection, key)
        fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".tmp-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(value, fh, indent=2, ensure_ascii=False, default=str)
                fh.write("\n")
            os.chmod(tmp, 0o600)
            os.replace(tmp, p)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
        return p

    def delete(self, collection: str, key: str) -> bool:
        p = self.path(collection, key)
        if p.exists():
            p.unlink()
            return True
        return False

    def list(self, collection: str) -> list[str]:
        d = self.home / collection
        if not d.exists():
            return []
        return sorted(p.stem for p in d.glob("*.json") if not p.name.startswith("."))

    def all(self, collection: str) -> list[Any]:
        return [self.read(collection, k) for k in self.list(collection)]

    @contextlib.contextmanager
    def lock(self, name: str = "global") -> Iterator[None]:
        """Inter-process lock so parallel workers never corrupt shared documents."""
        lock_dir = self.home / ".locks"
        lock_dir.mkdir(exist_ok=True)
        with open(lock_dir / f"{name}.lock", "w") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)

    # ---- audit log ---------------------------------------------------
    def audit(self, event: str, **data: Any) -> None:
        line = json.dumps({"ts": now_iso(), "event": event, **redact(data)}, ensure_ascii=False, default=str)
        p = self.home / "audit.log.jsonl"
        with self.lock("audit"), p.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
        with contextlib.suppress(OSError):
            os.chmod(p, 0o600)

    def audit_entries(self) -> list[dict]:
        p = self.home / "audit.log.jsonl"
        if not p.exists():
            return []
        return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
