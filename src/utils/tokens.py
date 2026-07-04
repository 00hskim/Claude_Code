"""Token counting helpers.

Maps to Claude Code's utils/tokens.ts.
Delegates to LLMClient for accurate counts, falls back to char estimate.
"""
from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..llm.base import LLMClient
    from ..llm.types import Message


def estimate_tokens_rough(messages: list["Message"], system: str = "") -> int:
    """Rough estimate: ~4 chars per token."""
    total = len(system)
    for m in messages:
        if isinstance(m.content, str):
            total += len(m.content)
        else:
            for block in m.content:
                total += len(str(block))
    return total // 4


def count_tokens(client: "LLMClient", messages: list["Message"], system: str = "") -> int:
    """Use LLM's count_tokens if available, else estimate."""
    try:
        return client.count_tokens(messages, system)
    except Exception:
        return estimate_tokens_rough(messages, system)
