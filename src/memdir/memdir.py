"""Memory directory operations: MEMORY.md index management.

Maps to Claude Code's memdir/memdir.ts.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path

from ..context import get_memory_dir


ENTRYPOINT_NAME = "MEMORY.md"
MAX_ENTRYPOINT_LINES = 200
MAX_ENTRYPOINT_BYTES = 25_000


@dataclass
class TruncationResult:
    content: str
    line_count: int
    byte_count: int
    was_line_truncated: bool
    was_byte_truncated: bool


def ensure_memory_dir() -> Path:
    """Create the per-project memory directory if absent. Returns its path."""
    d = get_memory_dir()
    d.mkdir(parents=True, exist_ok=True)
    return d


def truncate_entrypoint(raw: str) -> TruncationResult:
    """Truncate MEMORY.md to 200 lines / 25KB caps, appending a warning."""
    trimmed = raw.strip()
    contentl_lines = trimmed.split("\n")
    line_count = len(contentl_lines)
    byte_count = len(trimmed.encode("utf-8"))

    was_line = line_count > MAX_ENTRYPOINT_LINES
    was_byte = byte_count > MAX_ENTRYPOINT_BYTES

    if not was_line and not was_byte:
        return TruncationResult(trimmed, line_count, byte_count, False, False)

    truncated = (
        "\n".join(contentl_lines[:MAX_ENTRYPOINT_LINES]) if was_line else trimmed
    )
    if len(truncated.encode("utf-8")) > MAX_ENTRYPOINT_BYTES:
        # Trim at last newline before byte cap
        encoded = truncated.encode("utf-8")[:MAX_ENTRYPOINT_BYTES]
        truncated = encoded.decode("utf-8", errors="ignore")
        last_nl = truncated.rfind("\n")
        if last_nl > 0:
            truncated = truncated[:last_nl]

    reason = (
        f"{byte_count} bytes (limit {MAX_ENTRYPOINT_BYTES})"
        if was_byte and not was_line
        else f"{line_count} lines (limit {MAX_ENTRYPOINT_LINES})"
        if was_line and not was_byte
        else f"{line_count} lines and {byte_count} bytes"
    )

    return TruncationResult(
        content=(
            truncated
            + f"\n\n> WARNING: {ENTRYPOINT_NAME} exceeded {reason} — partial load. "
              "Keep index entries one line, ~150 chars; move detail to topic files."
        ),
        line_count=line_count,
        byte_count=byte_count,
        was_line_truncated=was_line,
        was_byte_truncated=was_byte,
    )


def load_memory_index() -> str:
    """Read MEMORY.md, return truncated content (empty string if absent)."""
    path = get_memory_dir() / ENTRYPOINT_NAME
    if not path.exists():
        return ""
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""
    return truncate_entrypoint(raw).content
