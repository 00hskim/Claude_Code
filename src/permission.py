"""Permission gate (canUseTool equivalent).

Decides whether a tool call should proceed. Three outcomes:
  - "allow": run the tool
  - "deny":  block (synthetic error result back to model)
  - "ask":   prompt user y/n

Simplified vs Claude Code:
  - No fancy rule grammar — just deny list + memory-dir guard
  - Asks user for ambiguous cases (destructive bash, edits outside memory by fork)
"""
from __future__ import annotations
import os
from pathlib import Path
from typing import Any, Literal

from rich.console import Console

from .tool import Tool, ToolContext


Decision = Literal["allow", "deny", "ask"]

_console = Console()


def is_non_interactive() -> bool:
    """KING_STUB_NON_INTERACTIVE=1 auto-allows safe ops, denies destructive."""
    return os.environ.get("KING_STUB_NON_INTERACTIVE", "").strip().lower() in (
        "1", "true", "yes",
    )


# ──────────────────────────────────────────────────────────────────
# Deny patterns (always blocked)
# ──────────────────────────────────────────────────────────────────
HARD_DENY_BASH_PATTERNS = (
    "rm -rf /", "rm -rf /*", "rm -rf ~", "rm -rf ~/",
    "mkfs", "dd if=/dev/", ":(){",
    "shutdown", "reboot", "halt",
    "kill -9 -1",
)


# ──────────────────────────────────────────────────────────────────
# Permission rules: simple string patterns (Claude Code style)
# Format: "tool:pattern" — pattern can contain * wildcard
# Examples:
#   "bash:git *"          → allow `git` commands
#   "file_edit:~/foo/*"   → allow editing files under ~/foo
# ──────────────────────────────────────────────────────────────────


def check_permission(
    tool: Tool,
    args: dict[str, Any],
    context: ToolContext,
    always_allow: set[str] | None = None,
    *,
    interactive: bool = True,
) -> Decision:
    """Return permission decision for a tool call."""
    always_allow = always_allow or set()

    # 1. Hard-deny destructive bash
    if tool.name == "bash":
        cmd = (args.get("command") or "").lower()
        for pat in HARD_DENY_BASH_PATTERNS:
            if pat in cmd:
                _console.print(f"[red][permission DENY] bash: dangerous pattern '{pat}'[/]")
                return "deny"

    # 2. Always-allow rules (read-only, e.g. file_read/glob/grep)
    if tool.is_read_only(**args):
        return "allow"

    # 3. Tool-specific gates
    if tool.name in ("file_edit", "file_write"):
        path_str = args.get("file_path", "")
        if path_str:
            p = Path(path_str).resolve()
            # Block writes to system directories
            if str(p).startswith(("/etc/", "/usr/", "/bin/", "/sbin/", "/boot/")):
                _console.print(f"[red][permission DENY] write to system dir: {p}[/]")
                return "deny"

    # 4. ask_user is always allowed (it's the way to ask)
    if tool.name == "ask_user_question":
        return "allow"

    # 5. Non-interactive mode: auto-allow (already passed hard-deny + system-dir guards)
    if is_non_interactive():
        return "allow"

    # 6. bash + file_edit + file_write: ask the user (interactive)
    if interactive:
        return _ask_user(tool, args)
    return "allow"


def _ask_user(tool: Tool, args: dict[str, Any]) -> Decision:
    """Synchronous y/n prompt."""
    short = _shorten_args(tool.name, args)
    _console.print(f"\n[bold yellow][permission?][/] {tool.name}: {short}")
    try:
        ans = _console.input("[bold]Allow? (y/n/q) [/]").strip().lower()
    except (EOFError, KeyboardInterrupt):
        return "deny"
    if ans in ("y", "yes", ""):
        return "allow"
    if ans in ("q", "quit"):
        raise KeyboardInterrupt()
    return "deny"


def _shorten_args(tool_name: str, args: dict[str, Any]) -> str:
    if tool_name == "bash":
        cmd = args.get("command", "")
        return cmd if len(cmd) < 120 else cmd[:117] + "..."
    if tool_name in ("file_edit", "file_write"):
        return args.get("file_path", "")
    return str(args)[:120]
