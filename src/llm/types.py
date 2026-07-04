"""Common types shared across LLM adapters.

Maps to Claude Code's types/message.ts (simplified).
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass
class ToolCall:
    """A single tool invocation requested by the model."""
    id: str
    name: str
    input: dict[str, Any]


@dataclass
class ToolResult:
    """Result of a tool call, sent back to the model."""
    tool_use_id: str
    content: str
    is_error: bool = False


@dataclass
class Message:
    """Conversation message. Role and content shape mimics Anthropic SDK."""
    role: Literal["user", "assistant", "system"]
    # content can be plain text OR a list of blocks (text/tool_use/tool_result)
    content: str | list[dict[str, Any]]
    uuid: str | None = None  # for memory extraction cursor tracking


@dataclass
class Usage:
    """Token usage stats."""
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0


@dataclass
class LLMResponse:
    """Normalized response from any LLM backend."""
    text: str  # plain text portion of the response
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: Literal["end_turn", "tool_use", "max_tokens", "error"] = "end_turn"
    usage: Usage = field(default_factory=Usage)
    raw: Any = None  # original provider response for debugging
