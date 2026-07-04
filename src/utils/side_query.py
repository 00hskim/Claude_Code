"""Side query — one-shot cheap LLM call.

Maps to Claude Code's utils/sideQuery.ts.
Uses a smaller/cheaper model (e.g. gemini-2.5-flash) for utility tasks
like memory selection.
"""
from __future__ import annotations
from typing import TYPE_CHECKING

from ..llm.gemini import GeminiClient
from ..llm.types import Message

if TYPE_CHECKING:
    pass


_cheap_client: GeminiClient | None = None


def _get_cheap_client() -> GeminiClient:
    global _cheap_client
    if _cheap_client is None:
        _cheap_client = GeminiClient(model_name="gemini-2.5-flash")
    return _cheap_client


def side_query(system: str, user: str, max_tokens: int = 512) -> str:
    """Send a single prompt to the cheap model, return text."""
    client = _get_cheap_client()
    response = client.call(
        messages=[Message(role="user", content=user)],
        system=system,
        max_tokens=max_tokens,
    )
    return response.text
