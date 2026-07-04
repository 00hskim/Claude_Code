"""Session memory — per-session .md, updated mid-conversation.

Maps to Claude Code's services/SessionMemory/sessionMemory.ts.
Simplified: token-threshold trigger only, single .md per session.
"""
from __future__ import annotations
from pathlib import Path
from typing import Callable, Optional, TYPE_CHECKING

from ..context import get_project_dir

if TYPE_CHECKING:
    from ..llm.base import LLMClient
    from ..llm.types import Message
    from ..tool import Tool


SESSION_MEMORY_PROMPT = """Update the session memory file with the most important running notes from this conversation so far.

Keep it short (max ~1000 chars). Overwrite the file completely each time.

The file path is: {session_memory_path}
Use file_write to overwrite. Include only:
- current goal
- key decisions made
- pending steps
- non-obvious context that would be lost otherwise

Do NOT save derivable info (code, file paths, git state).
"""


def get_session_memory_path(session_id: str) -> Path:
    return get_project_dir() / "session_memory" / f"{session_id}.md"


def should_extract_session_memory(
    token_count: int,
    tool_calls_since_last: int,
    *,
    init_threshold: int = 10_000,
    update_token_delta: int = 5_000,
    tool_call_threshold: int = 6,
    initialized: bool = False,
    tokens_at_last: int = 0,
) -> bool:
    """Simplified gate: token thresh + tool call thresh."""
    if not initialized:
        return token_count >= init_threshold
    return (
        (token_count - tokens_at_last) >= update_token_delta
        and tool_calls_since_last >= tool_call_threshold
    )


def run_session_memory_update(
    *,
    llm: "LLMClient",
    parent_messages: list["Message"],
    system: str,
    tools: list["Tool"],
    session_id: str,
    audit_emit: Optional[Callable[[str, dict], None]] = None,
) -> str | None:
    """Update session_memory/<sid>.md via forked agent."""
    from ..utils.forked_agent import run_forked_agent
    from ..memdir.paths import is_auto_mem_path
    from ..tool import Tool as _Tool, ToolContext

    path = get_session_memory_path(session_id)
    path.parent.mkdir(parents=True, exist_ok=True)

    sm_dir = str(path.parent.resolve())

    def can_use_tool(tool: _Tool, args: dict) -> str:
        if tool.name in ("file_read", "grep", "glob"):
            return "allow"
        if tool.name == "bash":
            return "allow" if tool.is_read_only(**args) else "deny"
        if tool.name in ("file_edit", "file_write"):
            fp = args.get("file_path") or ""
            try:
                from pathlib import Path as _P
                resolved = str(_P(fp).expanduser().resolve())
            except Exception:
                return "deny"
            return "allow" if resolved.startswith(sm_dir) else "deny"
        return "deny"

    context = ToolContext(cwd=sm_dir, memory_dir=sm_dir, read_files=set())
    if audit_emit:
        audit_emit("session_memory_triggered", {"path": str(path)})

    result = run_forked_agent(
        llm=llm,
        parent_messages=parent_messages,
        extra_user_prompt=SESSION_MEMORY_PROMPT.format(session_memory_path=str(path)),
        system=system,
        tools=tools,
        context=context,
        can_use_tool=can_use_tool,
        max_iters=4,
        audit_emit=audit_emit,
    )
    return result.final_text
