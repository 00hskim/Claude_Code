"""GrepTool — regex content search via ripgrep.

Maps to Claude Code's tools/GrepTool/.
Falls back to python regex if rg is not installed.
"""
from __future__ import annotations
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from ..tool import Tool, ToolContext


MAX_OUTPUT_CHARS = 50_000


class GrepTool(Tool):
    name = "grep"
    description = (
        "Search file contents using regex. Uses ripgrep when available, else Python regex. "
        "output_mode: 'content' (matched lines), 'files_with_matches' (just paths), 'count'."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "Regex pattern"},
            "path": {"type": "string", "description": "File or directory (default: cwd)"},
            "output_mode": {
                "type": "string",
                "enum": ["content", "files_with_matches", "count"],
            },
            "glob": {"type": "string", "description": "Filter by glob (e.g. *.py)"},
        },
        "required": ["pattern"],
    }

    def call(self, context: ToolContext, **kwargs: Any) -> str:
        pattern = kwargs.get("pattern", "")
        root = kwargs.get("path") or context.cwd
        output_mode = kwargs.get("output_mode") or "content"
        glob_filter = kwargs.get("glob")

        if shutil.which("rg"):
            return self._rg(pattern, root, output_mode, glob_filter)
        return self._py(pattern, root, output_mode, glob_filter)

    def is_read_only(self, **kwargs: Any) -> bool:
        return True

    # ──────────────────────────────────────────────────────────
    # ripgrep backend
    # ──────────────────────────────────────────────────────────
    def _rg(self, pattern: str, root: str, mode: str, glob: str | None) -> str:
        flags = []
        if mode == "files_with_matches":
            flags.append("-l")
        elif mode == "count":
            flags.append("-c")
        if glob:
            flags.extend(["-g", glob])
        try:
            proc = subprocess.run(
                ["rg", "--no-heading", "-n", *flags, pattern, root],
                capture_output=True,
                text=True,
                timeout=30,
            )
            out = proc.stdout or ""
            if not out:
                return "[no matches]"
            if len(out) > MAX_OUTPUT_CHARS:
                out = out[:MAX_OUTPUT_CHARS] + "\n[... truncated]"
            return out.strip()
        except Exception as e:
            return f"[ERROR] {type(e).__name__}: {e}"

    # ──────────────────────────────────────────────────────────
    # Python regex fallback
    # ──────────────────────────────────────────────────────────
    def _py(self, pattern: str, root: str, mode: str, glob: str | None) -> str:
        try:
            regex = re.compile(pattern)
        except re.error as e:
            return f"[ERROR] bad regex: {e}"

        root_path = Path(root)
        candidates: list[Path] = []
        if root_path.is_file():
            candidates = [root_path]
        else:
            glob_pat = glob or "**/*"
            for p in root_path.rglob(glob_pat):
                if p.is_file():
                    candidates.append(p)

        matches: list[str] = []
        per_file_counts: dict[str, int] = {}
        for f in candidates:
            try:
                text = f.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            for lineno, line in enumerate(text.splitlines(), start=1):
                if regex.search(line):
                    matches.append(f"{f}:{lineno}:{line}")
                    per_file_counts[str(f)] = per_file_counts.get(str(f), 0) + 1

        if not matches:
            return "[no matches]"

        if mode == "files_with_matches":
            return "\n".join(sorted(per_file_counts.keys()))
        if mode == "count":
            return "\n".join(f"{path}:{c}" for path, c in per_file_counts.items())

        joined = "\n".join(matches)
        if len(joined) > MAX_OUTPUT_CHARS:
            joined = joined[:MAX_OUTPUT_CHARS] + "\n[... truncated]"
        return joined
