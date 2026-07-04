"""AskUserQuestionTool — multiple-choice question to the user.

Maps to Claude Code's tools/AskUserQuestionTool/.
"""
from __future__ import annotations
from typing import Any

from rich.console import Console

from ..tool import Tool, ToolContext


_console = Console()


class AskUserQuestionTool(Tool):
    name = "ask_user_question"
    description = (
        "Ask the user a multiple-choice question to clarify ambiguity, gather preferences, "
        "or confirm a decision. The user can also type a free-form 'Other' response."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "question": {"type": "string", "description": "The question to ask"},
            "options": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "label": {"type": "string"},
                        "description": {"type": "string"},
                    },
                    "required": ["label"],
                },
                "minItems": 2,
                "maxItems": 4,
            },
        },
        "required": ["question", "options"],
    }

    def call(self, context: ToolContext, **kwargs: Any) -> str:
        question = kwargs.get("question", "")
        options = kwargs.get("options") or []
        if len(options) < 2 or len(options) > 4:
            return "[ERROR] options must have 2-4 entries"

        _console.print(f"\n[bold yellow][Q][/] {question}")
        for i, opt in enumerate(options, start=1):
            label = opt.get("label", "")
            desc = opt.get("description", "")
            line = f"  {i}. [bold]{label}[/]"
            if desc:
                line += f" — [dim]{desc}[/]"
            _console.print(line)
        _console.print(f"  {len(options) + 1}. [dim]Other (type your own)[/]")

        while True:
            try:
                raw = _console.input("[bold green]Choice: [/]").strip()
            except (EOFError, KeyboardInterrupt):
                return "[USER_ABORT]"
            if not raw:
                continue
            try:
                idx = int(raw)
            except ValueError:
                return raw  # treat as free-form "Other"
            if 1 <= idx <= len(options):
                return options[idx - 1].get("label", "")
            if idx == len(options) + 1:
                custom = _console.input("[bold green]> [/]").strip()
                return custom or "[USER_ABORT]"
            _console.print("[red]Invalid choice[/]")
