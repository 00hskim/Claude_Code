"""LLM client abstraction.

Any backend (Gemini, Claude, GPT, ...) implements this interface.
The agent core never depends on a specific provider.
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any

from .types import LLMResponse, Message


class LLMClient(ABC):
    """Provider-agnostic LLM client interface."""

    @abstractmethod
    def call(
        self,
        messages: list[Message],
        system: str,
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        """Send messages + tools, get normalized response."""
        ...

    @abstractmethod
    def count_tokens(self, messages: list[Message], system: str = "") -> int:
        """Count tokens for a message list. Used by compact threshold."""
        ...

    @abstractmethod
    def validate_credentials(self) -> bool:
        """Probe API to verify credentials. Used at startup."""
        ...

    @property
    @abstractmethod
    def model(self) -> str:
        """Model identifier."""
        ...
