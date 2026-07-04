"""Scan memory directory for topic files.

Maps to Claude Code's memdir/memoryScan.ts.
"""
from __future__ import annotations
import re
from dataclasses import dataclass
from pathlib import Path

from .memory_types import MemoryType, parse_memory_type


ENTRYPOINT_NAME = "MEMORY.md"


@dataclass
class MemoryHeader:
    file_path: str
    filename: str
    name: str
    description: str
    type: MemoryType | None
    mtime: float


_FRONTMATTER_RE = re.compile(
    r"^---\s*\n(.*?)\n---\s*\n", re.DOTALL
)


def parse_frontmatter(text: str) -> dict[str, str]:
    """Crude YAML frontmatter parser — just key: value pairs.

    Doesn't handle nested YAML; for our use case (name/description/type) that's fine.
    """
    m = _FRONTMATTER_RE.match(text)
    if not m:
        return {}
    block = m.group(1)
    out: dict[str, str] = {}
    for line in block.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        # Treat "metadata: { type: foo }" loosely
        if ":" in line:
            key, _, val = line.partition(":")
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and val:
                out[key] = val
    return out


def scan_memory_files(memory_dir: Path) -> list[MemoryHeader]:
    """Return all topic .md files (excluding MEMORY.md) with their headers."""
    if not memory_dir.exists():
        return []
    results: list[MemoryHeader] = []
    for path in memory_dir.glob("*.md"):
        if path.name == ENTRYPOINT_NAME:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        fm = parse_frontmatter(text)
        # Look for type field — could be at root or under metadata
        type_str = fm.get("type")
        if not type_str:
            # crude: search for "type: foo" anywhere in frontmatter section
            for k, v in fm.items():
                if k.lower().endswith("type"):
                    type_str = v
                    break
        results.append(
            MemoryHeader(
                file_path=str(path),
                filename=path.name,
                name=fm.get("name", path.stem),
                description=fm.get("description", ""),
                type=parse_memory_type(type_str),
                mtime=path.stat().st_mtime,
            )
        )
    return results


def format_memory_manifest(headers: list[MemoryHeader]) -> str:
    """Format memory list as a manifest for the selector LLM."""
    if not headers:
        return "(no memories)"
    lines = []
    for h in headers:
        t = h.type.value if h.type else "unknown"
        lines.append(f"- {h.filename} [{t}]: {h.description or '(no description)'}")
    return "\n".join(lines)
