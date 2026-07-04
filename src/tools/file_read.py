"""FileReadTool — read file contents with line numbers.

Maps to Claude Code's tools/FileReadTool/.
Simplified: text only (no PDF/notebook/image support).
"""
from __future__ import annotations
from pathlib import Path
from typing import Any

from ..tool import Tool, ToolContext


MAX_LINES_DEFAULT = 2000
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MiB


class FileReadTool(Tool):
    name = "file_read"
    description = (
        "Read a file from the local filesystem. Returns content with line numbers. "
        "Use offset/limit for large files."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "file_path": {"type": "string", "description": "Absolute path to file"},
            "offset": {"type": "integer", "description": "Start line (0-indexed)"},
            "limit": {"type": "integer", "description": f"Max lines (default {MAX_LINES_DEFAULT})"},
        },
        "required": ["file_path"],
    }

    def call(self, context: ToolContext, **kwargs: Any) -> str:
        path_str = kwargs.get("file_path", "")
        offset = int(kwargs.get("offset") or 0)
        limit = int(kwargs.get("limit") or MAX_LINES_DEFAULT)

        path = Path(path_str)
        if not path.is_absolute():
            return f"[ERROR] file_path must be absolute (got {path_str!r})"
        if not path.exists():
            return f"[ERROR] file not found: {path}"
        if path.is_dir():
            return f"[ERROR] path is a directory: {path}"

        try:
            size = path.stat().st_size
            if size > MAX_FILE_BYTES:
                return f"[ERROR] file too large: {size} bytes (max {MAX_FILE_BYTES})"

            text = path.read_text(encoding="utf-8", errors="replace")
            lines = text.splitlines()
            selected = lines[offset : offset + limit]
            numbered = "\n".join(
                f"{i + 1 + offset}\t{line}" for i, line in enumerate(selected)
            )

            # Track for read-before-edit
            context.read_files.add(str(path.resolve()))

            footer = ""
            if offset + limit < len(lines):
                footer = f"\n\n[... {len(lines) - offset - limit} more lines, use offset/limit to read more]"
            return numbered + footer
        except Exception as e:
            return f"[ERROR] {type(e).__name__}: {e}"

    def is_read_only(self, **kwargs: Any) -> bool:
        return True
