"""Auto-dream — periodic consolidation of persistent memories.

Maps to Claude Code's services/autoDream/.
Simplified: time gate + lock file, no session-count gate.
"""
from __future__ import annotations
import time
from pathlib import Path
from typing import Callable, Optional, TYPE_CHECKING

from ..context import get_memory_dir, get_project_dir
from ..memdir.paths import is_auto_memory_enabled, is_auto_mem_path

if TYPE_CHECKING:
    from ..llm.base import LLMClient
    from ..llm.types import Message
    from ..tool import Tool


LOCK_NAME = ".dream.lock"
LAST_CONSOLIDATED_NAME = ".last_consolidated"
DEFAULT_MIN_HOURS = 24


DREAM_PROMPT = """Review the memories in {memory_dir} and perform light consolidation:

1. Read MEMORY.md and a representative sample of topic files.
2. Identify:
   - Duplicate or near-duplicate memories — merge them.
   - Memories that contradict each other — pick one or mark which overrides.
   - Outdated memories (e.g. completed projects) — remove or archive.
3. Update MEMORY.md index to reflect changes.

Be conservative — when in doubt, leave the memory as-is.
Do NOT delete memories you are uncertain about.
"""


def _last_consolidated() -> float:
    f = get_project_dir() / LAST_CONSOLIDATED_NAME
    if not f.exists():
        return 0.0
    try:
        return float(f.read_text().strip())
    except Exception:
        return 0.0


def _mark_consolidated() -> None:
    f = get_project_dir() / LAST_CONSOLIDATED_NAME
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(str(time.time()))


def _try_lock() -> bool:
    """Best-effort exclusive lock via O_CREAT|O_EXCL."""
    f = get_project_dir() / LOCK_NAME
    f.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = f.open("x")
        fd.close()
        return True
    except FileExistsError:
        return False


def _release_lock() -> None:
    f = get_project_dir() / LOCK_NAME
    if f.exists():
        try:
            f.unlink()
        except Exception:
            pass


def should_run_dream(min_hours: int = DEFAULT_MIN_HOURS) -> bool:
    if not is_auto_memory_enabled():
        return False
    last = _last_consolidated()
    elapsed_hours = (time.time() - last) / 3600.0
    return elapsed_hours >= min_hours


def run_auto_dream(
    *,
    llm: "LLMClient",
    parent_messages: list["Message"],
    system: str,
    tools: list["Tool"],
    audit_emit: Optional[Callable[[str, dict], None]] = None,
) -> str | None:
    if not should_run_dream():
        return None
    if not _try_lock():
        return None
    try:
        from ..utils.forked_agent import run_forked_agent
        from ..tool import Tool as _Tool, ToolContext

        memory_dir = get_memory_dir()
        memory_dir.mkdir(parents=True, exist_ok=True)

        def can_use_tool(tool: _Tool, args: dict) -> str:
            if tool.name in ("file_read", "grep", "glob"):
                return "allow"
            if tool.name == "bash":
                return "allow" if tool.is_read_only(**args) else "deny"
            if tool.name in ("file_edit", "file_write"):
                fp = args.get("file_path") or ""
                return "allow" if is_auto_mem_path(fp) else "deny"
            return "deny"

        context = ToolContext(
            cwd=str(memory_dir), memory_dir=str(memory_dir), read_files=set()
        )

        if audit_emit:
            audit_emit("auto_dream_triggered", {"memory_dir": str(memory_dir)})

        result = run_forked_agent(
            llm=llm,
            parent_messages=parent_messages,
            extra_user_prompt=DREAM_PROMPT.format(memory_dir=str(memory_dir)),
            system=system,
            tools=tools,
            context=context,
            can_use_tool=can_use_tool,
            max_iters=8,
            audit_emit=audit_emit,
        )
        _mark_consolidated()
        return result.final_text
    finally:
        _release_lock()
