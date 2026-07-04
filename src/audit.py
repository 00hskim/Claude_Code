"""Audit event log (JSONL, structured events).

Maps to Claude Code's services/analytics/logEvent() (Datadog/BQ replaced with local JSONL).
Used for security research — every tool call, memory R/W, fork, permission decision logged.
"""
from __future__ import annotations
import json
import time
from pathlib import Path
from typing import Any

from .context import get_audit_dir


class AuditLogger:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.path: Path = get_audit_dir() / f"{session_id}.audit.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def event(self, name: str, **metadata: Any) -> None:
        record = {
            "ts": time.time(),
            "session_id": self.session_id,
            "event": name,
            **metadata,
        }
        try:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        except Exception:
            # Best-effort: never crash the agent on audit failure
            pass
