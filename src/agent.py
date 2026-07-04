"""ReAct main loop — orchestrates LLM <-> tool cycle.

Maps to Claude Code's QueryEngine.ts + query.ts (heavily simplified).

Flow per user input:
  user msg → LLM → if tool_use, dispatch tools → tool_result → LLM → ...
                 → if end_turn, return final text
After turn end:
  - micro_compact (clear old tool results)
  - auto_compact (summarize if near token limit)
  - extract_memories (forked agent, persists new .md files)
  - session_memory update (if threshold met)
  - auto_dream (24h gate)
"""
from __future__ import annotations
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any

from rich.console import Console

from .audit import AuditLogger
from .context import (
    build_system_context_section,
    ensure_dirs,
    get_cwd,
    get_memory_dir,
)
from .errors import call_with_retry
from .llm.base import LLMClient
from .llm.types import Message, ToolCall
from .memdir.find_relevant import find_relevant_memories
from .memdir.memdir import ensure_memory_dir, load_memory_index
from .memdir.paths import is_auto_memory_enabled
from .permission import Decision, check_permission
from .prompts import build_system_prompt
from .services.compact.auto_compact import (
    compact_conversation,
    is_compact_enabled,
    should_auto_compact,
)
from .services.compact.micro_compact import micro_compact
from .services.extract_memories import run_extract_memories
from .services.session_memory import (
    run_session_memory_update,
    should_extract_session_memory,
)
from .services.auto_dream import run_auto_dream
from .session import SessionStorage
from .tool import Tool, ToolContext

console = Console()
log = logging.getLogger("king_stub")


@dataclass
class AgentConfig:
    max_iterations: int = 30
    max_output_tokens: int = 4096
    enable_memory: bool = True
    enable_compact: bool = True
    enable_extract: bool = True
    enable_session_memory: bool = False  # off by default (like Claude Code)
    enable_auto_dream: bool = True


@dataclass
class _SessionStats:
    tokens_at_last_sm: int = 0
    sm_initialized: bool = False
    tool_calls_since_last_sm: int = 0
    already_surfaced: set[str] = field(default_factory=set)


class Agent:
    def __init__(
        self,
        llm: LLMClient,
        tools: list[Tool],
        config: AgentConfig | None = None,
        session_id: str | None = None,
    ):
        self.llm = llm
        self.tools = tools
        self.tools_by_name = {t.name: t for t in tools}
        self.tool_schemas = [t.to_schema() for t in tools]
        self.config = config or AgentConfig()

        ensure_dirs()
        if self.config.enable_memory and is_auto_memory_enabled():
            ensure_memory_dir()

        self.session = SessionStorage(session_id)
        self.audit = AuditLogger(self.session.session_id)
        self.audit.event("session_start", model=llm.model)

        self.messages: list[Message] = []
        self.stats = _SessionStats()
        self.context = ToolContext(
            cwd=get_cwd(),
            memory_dir=str(get_memory_dir()),
            read_files=set(),
        )

    # ──────────────────────────────────────────────────────────────────
    # Public
    # ──────────────────────────────────────────────────────────────────

    @property
    def session_id(self) -> str:
        return self.session.session_id

    def turn(self, user_input: str) -> str:
        """Process one user input, return final assistant text."""
        self.audit.event("user_input", content=user_input[:500])
        user_msg = Message(role="user", content=user_input, uuid=str(uuid.uuid4()))
        self.messages.append(user_msg)
        self.session.append({"role": "user", "content": user_input})

        system = self._build_system_prompt(user_input)
        final_text = self._react_loop(system)

        # Post-turn hooks
        self._post_turn(system)
        return final_text

    def list_session_ids(self) -> list[str]:
        return SessionStorage.list_sessions()

    # ──────────────────────────────────────────────────────────────────
    # Main loop
    # ──────────────────────────────────────────────────────────────────

    def _react_loop(self, system: str) -> str:
        final_text = ""
        for iteration in range(self.config.max_iterations):
            self.audit.event(
                "llm_call",
                model=self.llm.model,
                iteration=iteration,
                msg_count=len(self.messages),
            )
            try:
                response = call_with_retry(
                    lambda: self.llm.call(
                        messages=self.messages,
                        system=system,
                        tools=self.tool_schemas,
                        max_tokens=self.config.max_output_tokens,
                    )
                )
            except Exception as e:
                self.audit.event("llm_error", error=str(e))
                console.print(f"[red][API error] {e}[/]")
                return f"[ERROR] {e}"

            self.audit.event(
                "llm_response",
                stop_reason=response.stop_reason,
                input_tokens=response.usage.input_tokens,
                output_tokens=response.usage.output_tokens,
                tool_call_count=len(response.tool_calls),
            )
            log.debug(
                "iteration=%d stop=%s tools=%d",
                iteration,
                response.stop_reason,
                len(response.tool_calls),
            )

            # Build assistant turn
            assistant_blocks: list[dict[str, Any]] = []
            if response.text:
                assistant_blocks.append({"type": "text", "text": response.text})
                console.print(response.text)
            for tc in response.tool_calls:
                assistant_blocks.append(
                    {"type": "tool_use", "id": tc.id, "name": tc.name, "input": tc.input}
                )
            asst_msg = Message(role="assistant", content=assistant_blocks, uuid=str(uuid.uuid4()))
            self.messages.append(asst_msg)
            self.session.append({"role": "assistant", "content": assistant_blocks})

            if response.stop_reason != "tool_use" or not response.tool_calls:
                final_text = response.text
                break

            # Dispatch tools
            tool_results = self._dispatch_tools(response.tool_calls)
            self.messages.append(Message(role="user", content=tool_results, uuid=str(uuid.uuid4())))
            self.session.append({"role": "user", "content": tool_results})

        else:
            console.print(f"[yellow][warn] hit max_iterations={self.config.max_iterations}[/]")
        return final_text

    def _dispatch_tools(self, tool_calls: list[ToolCall]) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for tc in tool_calls:
            tool = self.tools_by_name.get(tc.name)
            if tool is None:
                self.audit.event("tool_unknown", tool=tc.name)
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tc.id,
                        "tool_name": tc.name,
                        "content": f"[ERROR] unknown tool: {tc.name}",
                    }
                )
                continue

            console.print(f"[dim cyan][Tool: {tc.name}][/]")
            log.debug("calling tool=%s input=%s", tc.name, tc.input)

            decision: Decision = check_permission(tool, tc.input, self.context)
            self.audit.event(
                "permission_check", tool=tc.name, decision=decision, input=tc.input
            )
            if decision == "deny":
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": tc.id,
                        "tool_name": tc.name,
                        "content": "[ERROR] permission denied by policy or user",
                    }
                )
                continue

            try:
                with console.status(f"Running {tc.name}..."):
                    output = tool.call(self.context, **tc.input)
            except Exception as e:  # noqa: BLE001
                output = f"[ERROR] {type(e).__name__}: {e}"
                self.audit.event("tool_error", tool=tc.name, error=str(e))
            else:
                self.audit.event(
                    "tool_result",
                    tool=tc.name,
                    output_size=len(output),
                    is_error=output.startswith("[ERROR]"),
                )

            preview = output[:200] + ("..." if len(output) > 200 else "")
            console.print(f"[dim green][→ {tc.name} done][/] [dim]{preview}[/]")
            self.stats.tool_calls_since_last_sm += 1
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": tc.id,
                    "tool_name": tc.name,
                    "content": output,
                }
            )
        return results

    # ──────────────────────────────────────────────────────────────────
    # Post-turn hooks
    # ──────────────────────────────────────────────────────────────────

    def _post_turn(self, system: str) -> None:
        # 1. Micro-compact (clear stale tool result content)
        if self.config.enable_compact:
            self.messages = micro_compact(self.messages)

        # 2. Auto-compact (summarize if tight)
        if self.config.enable_compact and is_compact_enabled():
            tokens = self.llm.count_tokens(self.messages, system)
            if should_auto_compact(tokens):
                self.audit.event("auto_compact_trigger", tokens=tokens)
                console.print(f"[yellow][compact] {tokens} tokens — summarizing...[/]")
                try:
                    result = compact_conversation(
                        llm=self.llm, messages=self.messages, system=system
                    )
                    if result.compacted:
                        self.messages = result.new_messages
                        self.audit.event(
                            "auto_compact_done",
                            tokens_before=result.tokens_before,
                            tokens_after=result.tokens_after,
                        )
                        console.print(
                            f"[dim green][compact] {result.tokens_before} → {result.tokens_after}[/]"
                        )
                except Exception as e:  # noqa: BLE001
                    self.audit.event("auto_compact_error", error=str(e))

        # 3. SessionMemory update (off by default)
        if self.config.enable_session_memory:
            tokens = self.llm.count_tokens(self.messages, system)
            if should_extract_session_memory(
                tokens,
                self.stats.tool_calls_since_last_sm,
                initialized=self.stats.sm_initialized,
                tokens_at_last=self.stats.tokens_at_last_sm,
            ):
                self.audit.event("session_memory_trigger", tokens=tokens)
                try:
                    run_session_memory_update(
                        llm=self.llm,
                        parent_messages=self.messages,
                        system=system,
                        tools=self.tools,
                        session_id=self.session_id,
                        audit_emit=lambda n, m: self.audit.event(n, **m),
                    )
                    self.stats.sm_initialized = True
                    self.stats.tokens_at_last_sm = tokens
                    self.stats.tool_calls_since_last_sm = 0
                except Exception as e:  # noqa: BLE001
                    self.audit.event("session_memory_error", error=str(e))

        # 4. Extract memories (fork, persists .md files)
        if self.config.enable_extract and is_auto_memory_enabled():
            try:
                run_extract_memories(
                    llm=self.llm,
                    parent_messages=self.messages,
                    system=system,
                    tools=self.tools,
                    audit_emit=lambda n, m: self.audit.event(n, **m),
                )
            except Exception as e:  # noqa: BLE001
                self.audit.event("extract_memories_error", error=str(e))

        # 5. Auto-dream (24h gate)
        if self.config.enable_auto_dream and is_auto_memory_enabled():
            try:
                run_auto_dream(
                    llm=self.llm,
                    parent_messages=self.messages,
                    system=system,
                    tools=self.tools,
                    audit_emit=lambda n, m: self.audit.event(n, **m),
                )
            except Exception as e:  # noqa: BLE001
                self.audit.event("auto_dream_error", error=str(e))

    # ──────────────────────────────────────────────────────────────────
    # System prompt assembly
    # ──────────────────────────────────────────────────────────────────

    def _build_system_prompt(self, user_input: str) -> str:
        system_context = build_system_context_section()
        memory_index = ""
        memory_dir_str: str | None = None
        if self.config.enable_memory and is_auto_memory_enabled():
            memory_dir_str = str(get_memory_dir())
            memory_index = load_memory_index()
            # Optionally enrich with findRelevantMemories
            try:
                relevant = find_relevant_memories(
                    user_input,
                    get_memory_dir(),
                    already_surfaced=self.stats.already_surfaced,
                )
                if relevant:
                    self.audit.event(
                        "memory_relevant_selected", paths=[r.path for r in relevant]
                    )
                    for rm in relevant:
                        self.stats.already_surfaced.add(rm.path)
                    memory_index += "\n\n## Relevant topic memories (full content)\n"
                    for rm in relevant:
                        try:
                            content = open(rm.path, encoding="utf-8").read()
                            memory_index += f"\n### {rm.path}\n{content}\n"
                        except Exception:
                            continue
            except Exception as e:  # noqa: BLE001
                self.audit.event("find_relevant_error", error=str(e))

        return build_system_prompt(
            system_context=system_context,
            memory_dir=memory_dir_str,
            memory_index=memory_index,
        )
