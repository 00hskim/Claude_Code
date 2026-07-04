"""Session transcript persistence (JSONL).

Maps to Claude Code's utils/sessionStorage.ts.
Append-only JSONL of all messages — supports /resume.
"""
from __future__ import annotations
import json
import uuid
from pathlib import Path
from typing import Any

from .context import get_sessions_dir


class SessionStorage:
    def __init__(self, session_id: str | None = None):
        self.session_id = session_id or str(uuid.uuid4())
        self.path: Path = get_sessions_dir() / f"{self.session_id}.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, message: dict[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(message, ensure_ascii=False, default=str) + "\n")

    def load(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        out: list[dict[str, Any]] = []
        with self.path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return out

    @classmethod
    def list_sessions(cls) -> list[str]:
        """Return session IDs in mtime descending order."""
        d = get_sessions_dir()
        if not d.exists():
            return []
        files = sorted(d.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
        return [f.stem for f in files]
