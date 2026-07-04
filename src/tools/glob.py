"""GlobTool — find files matching a pattern.

Maps to Claude Code's tools/GlobTool/.
"""
from __future__ import annotations
from pathlib import Path
from typing import Any

from ..tool import Tool, ToolContext


MAX_RESULTS = 100


class GlobTool(Tool):
    name = "glob"
    description = (
        "Find files matching a glob pattern (e.g. **/*.py, src/**/*.tsx). "
        f"Returns up to {MAX_RESULTS} paths sorted by modification time."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "Glob pattern"},
            "path": {"type": "string", "description": "Root directory (default: cwd)"},
        },
        "required": ["pattern"],
    }

    def call(self, context: ToolContext, **kwargs: Any) -> str:
        pattern = kwargs.get("pattern", "")
        root = Path(kwargs.get("path") or context.cwd)

        try:
            if not root.exists():
                return f"[ERROR] root not found: {root}"
            matches = list(root.rglob(pattern) if "/" not in pattern else root.glob(pattern))
            # Sort by mtime descending
            matches.sort(key=lambda p: p.stat().st_mtime if p.exists() else 0, reverse=True)
            truncated = matches[:MAX_RESULTS]
            footer = ""
            if len(matches) > MAX_RESULTS:
                footer = f"\n[... {len(matches) - MAX_RESULTS} more results truncated]"
            return "\n".join(str(p) for p in truncated) + footer
        except Exception as e:
            return f"[ERROR] {type(e).__name__}: {e}"

    def is_read_only(self, **kwargs: Any) -> bool:
        return True
