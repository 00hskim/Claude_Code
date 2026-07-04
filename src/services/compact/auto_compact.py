"""Auto-compact — summarize old messages when token budget tight.

Maps to Claude Code's services/compact/autoCompact.ts (heavily simplified).
"""
from __future__ import annotations
import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ...llm.base import LLMClient
    from ...llm.types import Message


# Approx Gemini 2.5 Pro context window
DEFAULT_CONTEXT_WINDOW = 1_000_000
AUTOCOMPACT_BUFFER_TOKENS = 50_000
MAX_OUTPUT_RESERVED = 20_000

KEEP_RECENT_MESSAGES = 6  # always keep tail


@dataclass
class CompactResult:
    compacted: bool
    new_messages: list["Message"]
    summary_text: str = ""
    tokens_before: int = 0
    tokens_after: int = 0


def is_compact_enabled() -> bool:
    if os.environ.get("DISABLE_COMPACT", "").lower() in ("1", "true", "yes"):
        return False
    if os.environ.get("DISABLE_AUTO_COMPACT", "").lower() in ("1", "true", "yes"):
        return False
    if os.environ.get("KING_STUB_SIMPLE", "").lower() in ("1", "true", "yes"):
        return False
    return True


def get_autocompact_threshold(context_window: int = DEFAULT_CONTEXT_WINDOW) -> int:
    return context_window - MAX_OUTPUT_RESERVED - AUTOCOMPACT_BUFFER_TOKENS


def should_auto_compact(token_count: int, context_window: int = DEFAULT_CONTEXT_WINDOW) -> bool:
    if not is_compact_enabled():
        return False
    return token_count >= get_autocompact_threshold(context_window)


COMPACT_SYSTEM_PROMPT = """You are summarizing a long agent-user conversation to free up context window space.

Produce a structured summary that preserves:
1. The user's overall goal and any explicit constraints.
2. Decisions made and their reasoning.
3. Tools used and their key results.
4. Current state — what's been done, what's pending.
5. Any user preferences or feedback expressed.

Be concise but specific. Output plain markdown. No preamble.
"""


def compact_conversation(
    *,
    llm: "LLMClient",
    messages: list["Message"],
    system: str,
    keep_tail: int = KEEP_RECENT_MESSAGES,
) -> CompactResult:
    """Replace older messages with a single summary message."""
    from ...llm.types import Message

    tokens_before = llm.count_tokens(messages, system)
    if len(messages) <= keep_tail + 2:
        return CompactResult(False, messages, tokens_before=tokens_before)

    # Split: head (to summarize) + tail (keep verbatim)
    head = messages[:-keep_tail]
    tail = messages[-keep_tail:]

    # Build a summarization request
    transcript_text = _serialize_messages(head)
    summary_resp = llm.call(
        messages=[Message(role="user", content=transcript_text)],
        system=COMPACT_SYSTEM_PROMPT,
        tools=[],
        max_tokens=MAX_OUTPUT_RESERVED,
    )
    summary = summary_resp.text or "(summary unavailable)"

    boundary = Message(
        role="user",
        content=f"<compact_boundary>\n# Summary of prior conversation\n{summary}\n</compact_boundary>",
    )
    new_messages = [boundary] + tail
    tokens_after = llm.count_tokens(new_messages, system)

    return CompactResult(
        compacted=True,
        new_messages=new_messages,
        summary_text=summary,
        tokens_before=tokens_before,
        tokens_after=tokens_after,
    )


def _serialize_messages(messages: list["Message"]) -> str:
    """Flatten messages to text for the summarizer."""
    lines: list[str] = []
    for m in messages:
        if isinstance(m.content, str):
            lines.append(f"[{m.role}]\n{m.content}")
        else:
            parts: list[str] = []
            for block in m.content:
                btype = block.get("type")
                if btype == "text":
                    parts.append(block.get("text", ""))
                elif btype == "tool_use":
                    parts.append(f"<tool_call name={block.get('name')!r} input={block.get('input')}>")
                elif btype == "tool_result":
                    parts.append(f"<tool_result>{block.get('content', '')}</tool_result>")
            lines.append(f"[{m.role}]\n" + "\n".join(parts))
    return "\n\n".join(lines)
