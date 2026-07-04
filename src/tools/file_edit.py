"""FileEditTool — string replacement edit, read-before-edit enforced.

Maps to Claude Code's tools/FileEditTool/.
"""
from __future__ import annotations
from pathlib import Path
from typing import Any

from ..tool import Tool, ToolContext


MAX_FILE_BYTES = 1024 * 1024 * 1024  # 1 GiB


class FileEditTool(Tool):
    name = "file_edit"
    description = (
        "Replace exact string in a file. Must read the file first (read-before-edit). "
        "old_string must be unique in the file unless replace_all is true."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "file_path": {"type": "string", "description": "Absolute path to file"},
            "old_string": {"type": "string", "description": "Text to replace (exact match)"},
            "new_string": {"type": "string", "description": "Replacement text"},
            "replace_all": {"type": "boolean", "description": "Replace all occurrences"},
        },
        "required": ["file_path", "old_string", "new_string"],
    }

    def call(self, context: ToolContext, **kwargs: Any) -> str:
        path_str = kwargs.get("file_path", "")
        old_string = kwargs.get("old_string", "")
        new_string = kwargs.get("new_string", "")
        replace_all = bool(kwargs.get("replace_all", False))

        path = Path(path_str)
        if not path.is_absolute():
            return f"[ERROR] file_path must be absolute (got {path_str!r})"
        # Reject UNC paths (NTLM hash leak vector)
        if path_str.startswith("\\\\") or path_str.startswith("//"):
            return "[ERROR] UNC paths not allowed"
        if not path.exists():
            return f"[ERROR] file not found: {path}"

        resolved = str(path.resolve())
        if resolved not in context.read_files:
            return (
                f"[ERROR] You must read this file with file_read before editing: {path}"
            )

        try:
            size = path.stat().st_size
            if size > MAX_FILE_BYTES:
                return f"[ERROR] file too large: {size} bytes"

            content = path.read_text(encoding="utf-8")
            if old_string not in content:
                return f"[ERROR] old_string not found in {path}"

            if replace_all:
                new_content = content.replace(old_string, new_string)
                count = content.count(old_string)
            else:
                count = content.count(old_string)
                if count > 1:
                    return (
                        f"[ERROR] old_string appears {count} times in {path}; "
                        "make it unique or pass replace_all=true"
                    )
                new_content = content.replace(old_string, new_string, 1)

            path.write_text(new_content, encoding="utf-8")
            return f"OK: replaced {count} occurrence(s) in {path}"
        except Exception as e:
            return f"[ERROR] {type(e).__name__}: {e}"
