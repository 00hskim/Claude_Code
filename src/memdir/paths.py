"""Path validation for memory directory.

Maps to Claude Code's memdir/paths.ts.
Simplified set of security checks (resolve + prefix match).
"""
from __future__ import annotations
import os
import re
from pathlib import Path

from ..context import get_memory_dir


def is_auto_memory_enabled() -> bool:
    """Mirror Claude Code's isAutoMemoryEnabled() (priority chain)."""
    raw = os.environ.get("KING_STUB_DISABLE_AUTO_MEMORY", "").strip().lower()
    if raw in ("1", "true", "yes"):
        return False
    simple = os.environ.get("KING_STUB_SIMPLE", "").strip().lower()
    if simple in ("1", "true", "yes"):
        return False
    return True


_DANGEROUS_PATTERNS = (
    "\x00",          # null byte
    "%2e%2e",        # URL-encoded ../
    "%2E%2E",
    "..\\",          # backslash traversal
)


def is_auto_mem_path(path: str | Path) -> bool:
    """Check if a path is *inside* the memory directory (after resolution)."""
    if not path:
        return False
    path_str = str(path)
    # Quick rejects
    for pat in _DANGEROUS_PATTERNS:
        if pat in path_str:
            return False
    if path_str.startswith("\\\\") or re.match(r"^//[^/]", path_str):
        return False  # UNC

    try:
        target = Path(path_str).expanduser().resolve()
        memory_root = get_memory_dir().resolve()
        return _is_subpath(target, memory_root)
    except (OSError, ValueError):
        return False


def _is_subpath(child: Path, parent: Path) -> bool:
    """True if `child` is `parent` or descendant of `parent`."""
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False
