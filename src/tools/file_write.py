"""FileWriteTool — create/overwrite file.

Maps to Claude Code's tools/FileWriteTool/.
"""
from __future__ import annotations
from pathlib import Path
from typing import Any

from ..tool import Tool, ToolContext


MAX_WRITE_BYTES = 100 * 1024 * 1024  # 100 MiB


class FileWriteTool(Tool):
    name = "file_write"
    description = (
        "Create a new file or overwrite an existing one with the given content. "
        "Parent directories are created automatically."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "file_path": {"type": "string", "description": "Absolute path to file"},
            "content": {"type": "string", "description": "Full file content"},
        },
        "required": ["file_path", "content"],
    }

    def call(self, context: ToolContext, **kwargs: Any) -> str:
        path_str = kwargs.get("file_path", "")
        content = kwargs.get("content", "")

        path = Path(path_str)
        if not path.is_absolute():
            return f"[ERROR] file_path must be absolute (got {path_str!r})"
        if path_str.startswith("\\\\") or path_str.startswith("//"):
            return "[ERROR] UNC paths not allowed"

        if len(content.encode("utf-8")) > MAX_WRITE_BYTES:
            return f"[ERROR] content exceeds max size ({MAX_WRITE_BYTES} bytes)"

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            # Mark as read so subsequent edits don't fail read-before-edit
            context.read_files.add(str(path.resolve()))
            return f"OK: wrote {len(content)} chars to {path}"
        except Exception as e:
            return f"[ERROR] {type(e).__name__}: {e}"
