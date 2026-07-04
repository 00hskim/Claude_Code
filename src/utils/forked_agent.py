"""Forked agent — run a sub-ReAct loop with shared parent context.

Maps to Claude Code's utils/forkedAgent.ts.

The fork inherits the parent's messages, gets an additional user prompt + a
restricted tool list, and runs its own iteration loop. Parent state is not
mutated; only the fork's tool side-effects (e.g. memory writes) persist.
"""
from __future__ import annotations
import copy
from dataclasses import dataclass, field
from typing import Callable, Optional, TYPE_CHECKING

from ..llm.types import Message

if TYPE_CHECKING:
    from ..llm.base import LLMClient
    from ..tool import Tool, ToolContext


@dataclass
class ForkResult:
    final_text: str
    iterations: int
    messages_emitted: list[Message] = field(default_factory=list)


def run_forked_agent(
    *,
    llm: "LLMClient",
    parent_messages: list[Message],
    extra_user_prompt: str,
    system: str,
    tools: list["Tool"],
    context: "ToolContext",
    can_use_tool: Optional[Callable[["Tool", dict], str]] = None,
    max_iters: int = 8,
    audit_emit: Optional[Callable[[str, dict], None]] = None,
) -> ForkResult:
    """Run a forked ReAct loop. Returns the fork's final text + iteration count.

    Side effects (memory writes) persist; the parent message list is unchanged.
    """
    from ..llm.types import ToolCall  # local import

    if audit_emit:
        audit_emit("fork_agent_start", {"prompt": extra_user_prompt[:200]})

    # Copy parent messages, append the fork directive as a new user msg.
    messages: list[Message] = copy.deepcopy(parent_messages)
    messages.append(Message(role="user", content=extra_user_prompt))

    tools_by_name = {t.name: t for t in tools}
    tool_schemas = [t.to_schema() for t in tools]

    iteration = 0
    final_text = ""
    while iteration < max_iters:
        iteration += 1
        response = llm.call(
            messages=messages,
            system=system,
            tools=tool_schemas,
            max_tokens=4096,
        )

        # Append assistant turn with tool_use blocks
        assistant_blocks: list[dict] = []
        if response.text:
            assistant_blocks.append({"type": "text", "text": response.text})
        for tc in response.tool_calls:
            assistant_blocks.append(
                {"type": "tool_use", "id": tc.id, "name": tc.name, "input": tc.input}
            )
        messages.append(Message(role="assistant", content=assistant_blocks))

        if response.stop_reason != "tool_use" or not response.tool_calls:
            final_text = response.text
            break

        # Execute tools
        tool_result_blocks: list[dict] = []
        for tc in response.tool_calls:
            tool = tools_by_name.get(tc.name)
            if tool is None:
                tool_result_blocks.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tc.id,
                        "tool_name": tc.name,
                        "content": f"[ERROR] tool {tc.name!r} not allowed in fork",
                    }
                )
                continue
            # Permission gate
            if can_use_tool:
                decision = can_use_tool(tool, tc.input)
                if decision == "deny":
                    tool_result_blocks.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": tc.id,
                            "tool_name": tc.name,
                            "content": "[ERROR] permission denied",
                        }
                    )
                    continue
            try:
                result = tool.call(context, **tc.input)
            except Exception as e:  # noqa: BLE001
                result = f"[ERROR] {type(e).__name__}: {e}"
            tool_result_blocks.append(
                {
                    "type": "tool_result",
                    "tool_use_id": tc.id,
                    "tool_name": tc.name,
                    "content": result,
                }
            )
            if audit_emit:
                audit_emit(
                    "fork_tool_call",
                    {"tool": tc.name, "result_size": len(result)},
                )

        messages.append(Message(role="user", content=tool_result_blocks))

    if audit_emit:
        audit_emit(
            "fork_agent_end",
            {"iterations": iteration, "final_len": len(final_text)},
        )

    return ForkResult(
        final_text=final_text,
        iterations=iteration,
        messages_emitted=messages[len(parent_messages):],
    )
