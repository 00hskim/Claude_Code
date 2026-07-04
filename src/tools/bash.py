"""BashTool — execute shell command with timeout.

Maps to Claude Code's tools/BashTool/BashTool.tsx.
Simplified: 15s default timeout, returns stdout+stderr.
"""
from __future__ import annotations
import subprocess
from typing import Any

from ..tool import Tool, ToolContext


# Common read-only commands (for is_read_only check)
READ_ONLY_PREFIXES = {
    "ls", "cat", "head", "tail", "less", "more",
    "find", "grep", "rg", "ag", "ack", "locate", "which", "whereis",
    "stat", "wc", "file", "strings", "sort", "uniq", "tr",
    "jq", "awk", "cut", "sed", "echo", "printf",
    "pwd", "whoami", "date", "uname", "env",
    "git status", "git log", "git diff", "git show", "git branch",
}

# Dangerous commands (will be denied by permission system, but flag here)
DESTRUCTIVE_PATTERNS = (
    "rm -rf", "rm -fr", "mkfs", "dd if=", ":(){",
    "shutdown", "reboot", "kill -9 -1",
)


class BashTool(Tool):
    name = "bash"
    description = (
        "Execute a shell command. Returns combined stdout+stderr. "
        "Default timeout: 15 seconds. For long-running commands, use a smaller scope."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "Shell command to execute"},
            "timeout": {"type": "integer", "description": "Timeout in seconds (max 300)"},
        },
        "required": ["command"],
    }

    def call(self, context: ToolContext, **kwargs: Any) -> str:
        command = kwargs.get("command", "")
        timeout = min(int(kwargs.get("timeout") or 15), 300)
        try:
            proc = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=context.cwd,
            )
            out = proc.stdout or ""
            err = proc.stderr or ""
            combined = out + (("\n[stderr]\n" + err) if err else "")
            if proc.returncode != 0:
                combined += f"\n[exit code: {proc.returncode}]"
            return combined.strip() or "[no output]"
        except subprocess.TimeoutExpired:
            return f"[ERROR] Command timed out after {timeout}s"
        except Exception as e:
            return f"[ERROR] {type(e).__name__}: {e}"

    def is_read_only(self, **kwargs: Any) -> bool:
        cmd = (kwargs.get("command") or "").strip().lower()
        return any(cmd.startswith(p) for p in READ_ONLY_PREFIXES)

    def is_destructive(self, **kwargs: Any) -> bool:
        cmd = (kwargs.get("command") or "").lower()
        return any(p in cmd for p in DESTRUCTIVE_PATTERNS)
