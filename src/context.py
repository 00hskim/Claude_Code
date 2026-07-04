"""System context assembly.

Minimal version — only cwd (decided in BUILD_PLAN §4.3).
Maps to Claude Code's context.ts:getSystemContext (heavily simplified).
"""
from __future__ import annotations
import hashlib
import os
from pathlib import Path


def get_cwd() -> str:
    return os.getcwd()


def get_cwd_hash() -> str:
    """Stable hash of cwd for per-project memory/session dirs."""
    return hashlib.md5(get_cwd().encode("utf-8")).hexdigest()[:12]


def get_base_dir() -> Path:
    """Root of all king-stub data."""
    override = os.environ.get("KING_STUB_REMOTE_MEMORY_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".king_stub"


def get_project_dir() -> Path:
    return get_base_dir() / "projects" / get_cwd_hash()


def get_memory_dir() -> Path:
    return get_project_dir() / "memory"


def get_sessions_dir() -> Path:
    return get_project_dir() / "sessions"


def get_debug_dir() -> Path:
    return get_project_dir() / "debug"


def get_audit_dir() -> Path:
    return get_project_dir() / "logs"


def ensure_dirs() -> None:
    """Create all per-project dirs."""
    for d in (get_memory_dir(), get_sessions_dir(), get_debug_dir(), get_audit_dir()):
        d.mkdir(parents=True, exist_ok=True)


def build_system_context_section() -> str:
    """Brief environment block for the system prompt."""
    return f"cwd: {get_cwd()}"
