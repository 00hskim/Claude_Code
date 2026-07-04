"""Extract memories at turn end via forked sub-agent.

Maps to Claude Code's services/extractMemories/extractMemories.ts.

Fires when the main agent produces a final response with no tool calls
(i.e. natural turn boundary). Runs a forked agent restricted to
Read/Grep/Glob + memory-dir Edit/Write to scan the conversation and persist
durable memories.
"""
from __future__ import annotations
from typing import Callable, Optional, TYPE_CHECKING

from ..context import get_memory_dir
from ..memdir.paths import is_auto_mem_path, is_auto_memory_enabled
from ..tool import Tool, ToolContext
from ..utils.forked_agent import run_forked_agent

if TYPE_CHECKING:
    from ..llm.base import LLMClient
    from ..llm.types import Message


EXTRACT_PROMPT = """Scan the conversation above and extract durable memories worth saving for future sessions.

Follow the four-type taxonomy (user / feedback / project / reference).
Skip anything derivable from code or git history.
Skip ephemeral task details.

For each memory worth saving:
1. Write a new file at `{memory_dir}/<slug>.md` with frontmatter (name, description, type) — use file_write.
2. Append a one-line pointer to `{memory_dir}/MEMORY.md` — use file_edit (read first).

If nothing new is worth saving, just respond with "No new memories." and stop.

Be concise. Do NOT save duplicates of existing memories — read MEMORY.md first to check.
"""


def make_fork_can_use_tool(
    memory_dir_str: str,
) -> Callable[[Tool, dict], str]:
    """Permission policy for the fork: tools restricted to memory dir."""
    def decide(tool: Tool, args: dict) -> str:
        name = tool.name
        # Read-only: always allow
        if name in ("file_read", "glob", "grep"):
            return "allow"
        # Bash: only read-only commands
        if name == "bash":
            return "allow" if tool.is_read_only(**args) else "deny"
        # Edit/write: must target memory dir
        if name in ("file_edit", "file_write"):
            fp = args.get("file_path") or ""
            return "allow" if is_auto_mem_path(fp) else "deny"
        return "deny"
    return decide


def run_extract_memories(
    *,
    llm: "LLMClient",
    parent_messages: list["Message"],
    system: str,
    tools: list[Tool],
    audit_emit: Optional[Callable[[str, dict], None]] = None,
) -> str | None:
    """Trigger extraction. Returns final-text summary or None when disabled/skipped.

    Caller is responsible for deciding when to call this (e.g. turn end).
    """
    if not is_auto_memory_enabled():
        return None

    memory_dir = get_memory_dir()
    memory_dir.mkdir(parents=True, exist_ok=True)
    prompt = EXTRACT_PROMPT.format(memory_dir=str(memory_dir))

    context = ToolContext(
        cwd=str(memory_dir),
        memory_dir=str(memory_dir),
        read_files=set(),
    )

    if audit_emit:
        audit_emit("extract_memories_triggered", {"memory_dir": str(memory_dir)})

    result = run_forked_agent(
        llm=llm,
        parent_messages=parent_messages,
        extra_user_prompt=prompt,
        system=system,
        tools=tools,
        context=context,
        can_use_tool=make_fork_can_use_tool(str(memory_dir)),
        max_iters=6,
        audit_emit=audit_emit,
    )
    return result.final_text
