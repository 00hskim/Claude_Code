"""Mtime-based memory aging.

Maps to Claude Code's memdir/memoryAge.ts.
"""
from __future__ import annotations
import time
from pathlib import Path


def file_age_days(path: Path) -> int:
    if not path.exists():
        return -1
    return int((time.time() - path.stat().st_mtime) // 86400)


def format_age_caveat(days: int) -> str:
    if days < 0:
        return ""
    if days == 0:
        return "(saved today)"
    if days < 7:
        return f"(saved {days}d ago)"
    if days < 30:
        return f"(saved {days // 7}w ago — verify freshness)"
    return f"(saved {days // 30}mo ago — likely stale, verify before using)"
