"""Tool interface (Tool.ts equivalent).

Every tool implements this contract:
  - name: identifier model uses
  - description: shown to model in tool list
  - input_schema: JSON schema for arguments
  - call(): the actual implementation
"""
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class ToolContext:
    """Per-call context passed to tools."""
    cwd: str
    memory_dir: str
    # File path → was-read-this-session set (read-before-edit enforcement)
    read_files: set[str]


class Tool(ABC):
    name: str = ""
    description: str = ""
    input_schema: dict[str, Any] = {}

    @abstractmethod
    def call(self, context: ToolContext, **kwargs: Any) -> str:
        """Execute the tool. Returns a string result."""
        ...

    def is_read_only(self, **kwargs: Any) -> bool:
        """Override: True if this invocation doesn't modify state."""
        return False

    def is_destructive(self, **kwargs: Any) -> bool:
        """Override: True if this could cause irreversible damage."""
        return False

    def to_schema(self) -> dict[str, Any]:
        """Schema sent to LLM."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema,
        }
