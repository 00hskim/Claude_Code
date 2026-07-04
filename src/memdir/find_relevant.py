"""Find relevant memories for a query using a cheap LLM (sideQuery).

Maps to Claude Code's memdir/findRelevantMemories.ts.
"""
from __future__ import annotations
import json
import re
from dataclasses import dataclass
from pathlib import Path

from ..utils.side_query import side_query
from .memory_scan import format_memory_manifest, scan_memory_files


MAX_SELECTED = 5


@dataclass
class RelevantMemory:
    path: str
    mtime: float


_SELECT_SYSTEM = """You are selecting memories that will be useful to an AI coding agent processing a user's query.

Given the user's query and a list of available memory files (filename + type + description), return at most 5 filenames that will CLEARLY help.

Rules:
- Be selective. If unsure, exclude.
- Return JSON only: {"selected": ["filename1.md", "filename2.md"]}
- If nothing is clearly useful, return {"selected": []}.
"""


def find_relevant_memories(
    query: str,
    memory_dir: Path,
    already_surfaced: set[str] | None = None,
) -> list[RelevantMemory]:
    """Scan memory dir, ask cheap LLM to pick up to 5 relevant files."""
    already = already_surfaced or set()
    headers = [
        h for h in scan_memory_files(memory_dir) if h.file_path not in already
    ]
    if not headers:
        return []

    manifest = format_memory_manifest(headers)
    user = f"User query: {query}\n\nAvailable memories:\n{manifest}"

    try:
        raw = side_query(_SELECT_SYSTEM, user, max_tokens=256)
    except Exception:
        return []

    selected_names = _parse_selected(raw)
    valid = {h.filename: h for h in headers}
    out: list[RelevantMemory] = []
    for name in selected_names[:MAX_SELECTED]:
        h = valid.get(name)
        if h:
            out.append(RelevantMemory(path=h.file_path, mtime=h.mtime))
    return out


def _parse_selected(raw: str) -> list[str]:
    """Tolerate model output variations — find JSON, else extract filenames."""
    # Find first {...} block
    match = re.search(r"\{.*?\}", raw, re.DOTALL)
    if match:
        try:
            obj = json.loads(match.group(0))
            sel = obj.get("selected")
            if isinstance(sel, list):
                return [str(x) for x in sel if isinstance(x, str)]
        except json.JSONDecodeError:
            pass
    # Fallback: look for .md filenames in the text
    return re.findall(r"[\w_-]+\.md", raw)
