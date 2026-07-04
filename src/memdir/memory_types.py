"""Memory type taxonomy.

Maps to Claude Code's memdir/memoryTypes.ts.
"""
from __future__ import annotations
from enum import Enum


class MemoryType(str, Enum):
    USER = "user"
    FEEDBACK = "feedback"
    PROJECT = "project"
    REFERENCE = "reference"


VALID_TYPES = {t.value for t in MemoryType}


def parse_memory_type(raw: str | None) -> MemoryType | None:
    """Parse a frontmatter type string. Unknown → None (degrade gracefully)."""
    if not raw:
        return None
    try:
        return MemoryType(raw.lower())
    except ValueError:
        return None
