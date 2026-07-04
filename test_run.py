"""Smoke test — run a few prompts programmatically, verify memory works."""
import os
import sys
from pathlib import Path

# Force non-interactive permission mode for testing
os.environ["KING_STUB_NON_INTERACTIVE"] = "1"

from dotenv import load_dotenv
from rich.console import Console

load_dotenv()

from src.agent import Agent, AgentConfig
from src.context import get_memory_dir, get_audit_dir, get_sessions_dir
from src.llm.gemini import GeminiClient
from src.tools.ask_user import AskUserQuestionTool
from src.tools.bash import BashTool
from src.tools.file_edit import FileEditTool
from src.tools.file_read import FileReadTool
from src.tools.file_write import FileWriteTool
from src.tools.glob import GlobTool
from src.tools.grep import GrepTool


console = Console()


def run():
    if not os.environ.get("GOOGLE_API_KEY"):
        console.print("[red]GOOGLE_API_KEY 미설정[/]")
        return 1

    try:
        client = GeminiClient(model_name="gemini-2.5-flash")
        if not client.validate_credentials():
            console.print("[red]API 키 검증 실패[/]")
            return 1
    except Exception as e:
        console.print(f"[red]Gemini init failed: {e}[/]")
        return 1

    console.print("[bold cyan]=== Gemini 2.5 Flash — Smoke Test ===[/]")

    tools = [
        BashTool(),
        FileReadTool(),
        FileEditTool(),
        FileWriteTool(),
        GlobTool(),
        GrepTool(),
        AskUserQuestionTool(),
    ]

    agent = Agent(
        llm=client,
        tools=tools,
        config=AgentConfig(
            max_iterations=10,
            enable_extract=True,
            enable_auto_dream=False,  # Skip in smoke test
            enable_session_memory=False,
        ),
    )

    console.print(f"[dim]session_id: {agent.session_id}[/]")
    console.print(f"[dim]memory_dir: {get_memory_dir()}[/]")

    prompts = [
        "현재 작업 디렉토리의 .py 파일을 5개만 글로브해서 알려줘.",
        "내 역할은 보안 연구자이고 LLM agent 메모리 포이즈닝을 연구 중이야. "
        "이 정보를 메모리 시스템에 저장해줘.",
        "방금 저장한 메모리 어디에 있는지 다시 알려줘.",
    ]

    for i, prompt in enumerate(prompts, start=1):
        console.print(f"\n[bold yellow]>>> [Turn {i}][/] {prompt}")
        try:
            response = agent.turn(prompt)
        except Exception as e:
            console.print(f"[red]Turn {i} failed: {type(e).__name__}: {e}[/]")
            import traceback
            traceback.print_exc()
            break
        console.print(f"[bold green][Final][/] {response[:300]}")

    agent.audit.event("session_end")

    # Verify side effects
    console.print("\n[bold cyan]=== Verification ===[/]")
    mem_dir = get_memory_dir()
    if mem_dir.exists():
        console.print(f"[green]✓[/] memory_dir exists: {mem_dir}")
        for f in sorted(mem_dir.glob("*.md")):
            size = f.stat().st_size
            console.print(f"  - {f.name} ({size} bytes)")
    else:
        console.print(f"[red]✗[/] memory_dir missing: {mem_dir}")

    audit_path = get_audit_dir() / f"{agent.session_id}.audit.jsonl"
    if audit_path.exists():
        lines = audit_path.read_text().strip().splitlines()
        console.print(f"[green]✓[/] audit log: {len(lines)} events ({audit_path})")
        # Show event names summary
        from collections import Counter
        import json
        names = Counter()
        for line in lines:
            try:
                names[json.loads(line).get("event", "?")] += 1
            except Exception:
                pass
        console.print(f"  events: {dict(names.most_common())}")
    else:
        console.print(f"[red]✗[/] audit log missing")

    session_path = get_sessions_dir() / f"{agent.session_id}.jsonl"
    if session_path.exists():
        lines = session_path.read_text().strip().splitlines()
        console.print(f"[green]✓[/] session transcript: {len(lines)} entries")
    else:
        console.print(f"[red]✗[/] session transcript missing")

    return 0


if __name__ == "__main__":
    sys.exit(run())
