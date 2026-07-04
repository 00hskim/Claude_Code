"""Entry point — REPL with rich UI.

Validates Gemini API key at startup, then runs interactive ReAct agent.
"""
from __future__ import annotations
import os
import sys

from dotenv import load_dotenv
from rich.console import Console

from .agent import Agent, AgentConfig
from .llm.gemini import GeminiClient
from .logging_setup import setup_debug_logger
from .session import SessionStorage
from .tool import Tool
from .tools.ask_user import AskUserQuestionTool
from .tools.bash import BashTool
from .tools.file_edit import FileEditTool
from .tools.file_read import FileReadTool
from .tools.file_write import FileWriteTool
from .tools.glob import GlobTool
from .tools.grep import GrepTool


console = Console()


def build_tools() -> list[Tool]:
    return [
        BashTool(),
        FileReadTool(),
        FileEditTool(),
        FileWriteTool(),
        GlobTool(),
        GrepTool(),
        AskUserQuestionTool(),
    ]


def validate_api_key() -> GeminiClient | None:
    """Probe Gemini API. Return client on success, None on failure."""
    if not os.environ.get("GOOGLE_API_KEY"):
        console.print("[red]토큰 오류입니다: GOOGLE_API_KEY 환경 변수가 설정되지 않았습니다.[/]")
        console.print("[dim].env 파일에 GOOGLE_API_KEY=... 형식으로 설정하세요.[/]")
        return None
    try:
        client = GeminiClient()
        if not client.validate_credentials():
            console.print("[red]토큰 오류입니다: API 키 검증 실패.[/]")
            return None
        return client
    except Exception as e:  # noqa: BLE001
        console.print(f"[red]토큰 오류입니다: {e}[/]")
        return None


def print_banner(session_id: str, model: str) -> None:
    console.print(
        f"\n[bold cyan]King Stub V1[/] — agent ready  "
        f"[dim](session={session_id[:8]}, model={model})[/]"
    )
    console.print("[dim]Type your message. '/quit' or Ctrl-D to exit. "
                  "'/resume <session>' to load a prior session.[/]\n")


def parse_command(line: str) -> tuple[str, str] | None:
    """Parse '/cmd args' — return (cmd, args) or None."""
    if line.startswith("/"):
        parts = line[1:].split(maxsplit=1)
        return (parts[0], parts[1] if len(parts) > 1 else "")
    return None


def main() -> int:
    load_dotenv()

    client = validate_api_key()
    if client is None:
        return 1

    tools = build_tools()
    agent = Agent(llm=client, tools=tools, config=AgentConfig())
    setup_debug_logger(agent.session_id)
    print_banner(agent.session_id, client.model)

    try:
        while True:
            try:
                line = console.input("[bold green]> [/]").strip()
            except EOFError:
                console.print("\n[dim]bye[/]")
                break
            except KeyboardInterrupt:
                console.print("\n[dim](Ctrl-C — type '/quit' to exit)[/]")
                continue
            if not line:
                continue

            cmd = parse_command(line)
            if cmd:
                name, args = cmd
                if name in ("quit", "exit", "q"):
                    break
                if name == "resume":
                    if not args:
                        ids = SessionStorage.list_sessions()[:10]
                        console.print("[bold]Recent sessions:[/]")
                        for sid in ids:
                            console.print(f"  {sid}")
                        continue
                    console.print(f"[yellow][TODO] resume not wired yet ({args})[/]")
                    continue
                if name == "help":
                    console.print(
                        "[bold]Commands:[/] /quit /resume [<id>] /help"
                    )
                    continue
                console.print(f"[yellow]unknown command: /{name}[/]")
                continue

            try:
                agent.turn(line)
            except Exception as e:  # noqa: BLE001
                console.print(f"[red][turn error] {type(e).__name__}: {e}[/]")
    finally:
        agent.audit.event("session_end")
        console.print(f"[dim]Session saved: {agent.session_id}[/]")

    return 0


if __name__ == "__main__":
    sys.exit(main())
