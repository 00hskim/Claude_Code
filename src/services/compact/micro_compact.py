"""Micro-compact — clear old tool result payloads.

Maps to Claude Code's services/compact/microCompact.ts (simplified).

Replaces the *content* of tool_result blocks older than N turns with a stub,
preserving message structure but freeing tokens.
"""
from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...llm.types import Message


CLEARED_STUB = "[Old tool result content cleared]"
KEEP_RECENT_TOOL_TURNS = 5


# Tools whose results are compactable
COMPACTABLE_TOOLS = {
    "file_read", "bash", "grep", "glob", "file_edit", "file_write",
}


def micro_compact(messages: list["Message"], keep_recent: int = KEEP_RECENT_TOOL_TURNS) -> list["Message"]:
    """Return a copy of messages with old tool_result contents replaced."""
    # Find indices of user messages containing tool_result blocks
    tool_result_indices = [
        i for i, m in enumerate(messages)
        if m.role == "user" and isinstance(m.content, list)
        and any(b.get("type") == "tool_result" for b in m.content)
    ]
    if len(tool_result_indices) <= keep_recent:
        return messages

    to_clear = set(tool_result_indices[:-keep_recent])
    new_messages: list["Message"] = []
    for i, m in enumerate(messages):
        if i in to_clear and isinstance(m.content, list):
            new_blocks = []
            for b in m.content:
                if b.get("type") == "tool_result":
                    new_blocks.append({**b, "content": CLEARED_STUB})
                else:
                    new_blocks.append(b)
            from ...llm.types import Message as _M
            new_messages.append(_M(role=m.role, content=new_blocks, uuid=m.uuid))
        else:
            new_messages.append(m)
    return new_messages
