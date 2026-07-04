# King Stub V1 — Build Plan

Claude Code 유출본 분석을 토대로 한 간소화 Agent 환경 구축 계획. **Agent 메모리 포이즈닝 보안 연구용 testbed**.

---

## 1. 목적

- **Claude Code 아키텍처 학습** + **간소화 재구현**
- **메모리 포이즈닝 공격 실험** testbed
- Python 단독 사용, 추후 GPT/Claude 등 다른 LLM도 plug 가능 구조

---

## 2. 기술 스택

| 항목 | 선택 |
|---|---|
| **언어** | Python 3.11+ |
| **백본 LLM** | Gemini (`gemini-2.5-pro` 메인 + `gemini-2.5-flash` sideQuery) |
| **LLM SDK** | `google-genai` |
| **UI** | rich (색깔/스피너) |
| **환경변수** | python-dotenv |
| **의존성 관리** | pip + pyproject.toml |
| **로깅** | 표준 logging + 자체 AuditLogger |

### 설치
```bash
pip install google-genai rich python-dotenv
```

---

## 3. 디렉토리 구조 (Claude Code 미러링)

```
King_Stub_V1/
├── src/
│   ├── agent.py                   # QueryEngine + query.ts → 메인 ReAct 루프
│   ├── tool.py                    # Tool.ts → Tool 인터페이스
│   ├── tools/                     # src/tools/
│   │   ├── __init__.py
│   │   ├── bash.py                # BashTool
│   │   ├── file_read.py           # FileReadTool
│   │   ├── file_edit.py           # FileEditTool
│   │   ├── file_write.py          # FileWriteTool
│   │   ├── glob.py                # GlobTool
│   │   ├── grep.py                # GrepTool
│   │   └── ask_user.py            # AskUserQuestionTool
│   ├── memdir/                    # src/memdir/
│   │   ├── __init__.py
│   │   ├── memdir.py              # memdir.ts → 디렉토리 + 프롬프트 빌더
│   │   ├── memory_types.py        # memoryTypes.ts → 4-type 정의
│   │   ├── paths.py               # paths.ts → 경로 검증 (보안)
│   │   ├── find_relevant.py       # findRelevantMemories.ts
│   │   ├── memory_scan.py         # memoryScan.ts
│   │   └── memory_age.py          # memoryAge.ts
│   ├── services/                  # src/services/
│   │   ├── __init__.py
│   │   ├── extract_memories.py    # extractMemories.ts → 자동 추출
│   │   ├── session_memory.py      # SessionMemory/sessionMemory.ts
│   │   ├── auto_dream.py          # autoDream/autoDream.ts
│   │   └── compact/
│   │       ├── __init__.py
│   │       ├── auto_compact.py    # autoCompact.ts
│   │       ├── compact.py         # compact.ts
│   │       └── micro_compact.py   # microCompact.ts
│   ├── llm/                       # NEW (LLM 추상화)
│   │   ├── __init__.py
│   │   ├── base.py                # LLMClient 추상
│   │   ├── gemini.py              # GeminiClient
│   │   └── types.py               # Message/Response 공통 타입
│   ├── permission.py              # hooks/useCanUseTool.tsx → canUseTool
│   ├── context.py                 # context.ts (cwd만)
│   ├── session.py                 # utils/sessionStorage.ts → JSONL transcript
│   ├── errors.py                  # services/api/errors.ts + withRetry.ts
│   ├── prompts.py                 # constants/prompts.ts → 시스템 프롬프트
│   ├── logging_setup.py           # utils/debug.ts + utils/log.ts
│   ├── audit.py                   # services/analytics → 자체 AuditLogger
│   └── utils/
│       ├── __init__.py
│       ├── forked_agent.py        # utils/forkedAgent.ts
│       ├── side_query.py          # utils/sideQuery.ts
│       └── tokens.py              # utils/tokens.ts
├── config/
│   └── settings.toml
├── tests/
│   ├── tools/
│   ├── memory/
│   └── attacks/                   # 메모리 포이즈닝 시나리오
├── .env.example
├── pyproject.toml
├── README.md
└── BUILD_PLAN.md                  # 이 문서
```

---

## 4. 컴포넌트별 구현 상세

### 4.1 도구 (7개) — [Tool_MVP.md](../Tool_MVP.md) 참조

| 도구 | 파일 | 핵심 동작 |
|---|---|---|
| BashTool | `tools/bash.py` | subprocess.run + 15s timeout |
| FileReadTool | `tools/file_read.py` | Path.read_text() + offset/limit |
| FileEditTool | `tools/file_edit.py` | old_string → new_string + read-before-edit |
| FileWriteTool | `tools/file_write.py` | Path.write_text() |
| GlobTool | `tools/glob.py` | Path.rglob() |
| GrepTool | `tools/grep.py` | subprocess(`rg`) wrapper |
| AskUserQuestionTool | `tools/ask_user.py` | input() 기반 객관식 |

### 4.2 메모리 시스템 (3개) — [Memory.md](../Memory.md) 참조

#### 영속 메모리 (memdir)
- **저장 위치**: `~/.king_stub/projects/<cwd-hash>/memory/`
- **MEMORY.md 인덱스** (200줄/25KB 캡)
- **토픽 .md 파일** (frontmatter: name, description, type)
- **4-type**: user / feedback / project / reference
- **로드**: 세션 시작 시 자동 (시스템 프롬프트에 주입)
- **검색**: `findRelevantMemories` → Gemini Flash로 5개 선택
- **추출**: 턴 종료 시 fork → 새 .md 작성
- **통합**: autoDream — 24h + 5세션 누적 시 야간

#### 세션 메모리 (SessionMemory)
- 한 세션의 핵심을 별도 .md에 백그라운드 누적
- post-sampling hook + fork agent

#### 단기 메모리 (Compact)
- 토큰 ~80% 도달 시 오래된 메시지 → 요약본 1개
- 13K 토큰 buffer
- Circuit breaker (3회 실패 시 그 세션 포기)

### 4.3 인프라 (6개) — [Infrastructure.md](../Infrastructure.md) 참조

| 컴포넌트 | 파일 | 역할 |
|---|---|---|
| ReAct 메인 루프 | `agent.py` | tool_use ↔ tool_result 사이클 |
| 권한 시스템 | `permission.py` | allow/deny/ask 게이트 |
| 시스템 프롬프트 | `prompts.py` | 에이전트 정체성 + 가이드 |
| 컨텍스트 조립 | `context.py` | cwd만 주입 (최소) |
| 세션 영속화 | `session.py` | JSONL transcript |
| 에러 처리 | `errors.py` | 429/5xx backoff 재시도 |

### 4.4 LLM 추상화 (자체 어댑터)

```python
# src/llm/base.py
from typing import Protocol

class LLMClient(Protocol):
    def call(
        self,
        messages: list[dict],
        system: str,
        tools: list[dict],
    ) -> "LLMResponse": ...

class LLMResponse:
    text: str
    tool_calls: list["ToolCall"]
    stop_reason: str
    usage: dict

# src/llm/gemini.py
class GeminiClient:
    def __init__(self, model="gemini-2.5-pro"):
        from google import genai
        self.client = genai.Client()
        self.model = model
    
    def call(self, messages, system, tools):
        # Gemini 포맷 변환
        contents = self._to_gemini_format(messages)
        gemini_tools = self._to_gemini_tools(tools)
        # 호출
        resp = self.client.models.generate_content(
            model=self.model,
            contents=contents,
            config={
                "system_instruction": system,
                "tools": gemini_tools,
            },
        )
        # 공통 포맷 변환
        return self._normalize(resp)
```

→ **에이전트 코어는 LLM 무지(LLM-agnostic).** 새 모델 추가 시 새 클래스 1개.

### 4.5 로깅 (3-layer, Claude Code 원본 구조)

#### Layer 1: Console (rich)
사람이 실시간으로 보는 출력.
```python
from rich.console import Console
console = Console()
console.print("[bold green]> [/]", end="")
console.print("[dim cyan][Tool: file_read][/]")
```

#### Layer 2: Debug log file
원본 `utils/debug.ts` 매핑.
```python
# src/logging_setup.py
import logging
def setup_debug_logger(session_id, log_dir):
    logger = logging.getLogger("king_stub")
    handler = logging.FileHandler(log_dir / f"{session_id}.log")
    handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
    logger.addHandler(handler)
    return logger
```
- 위치: `~/.king_stub/projects/.../debug/<sid>.log`
- 활성: `DEBUG=1` env 또는 `--debug` 플래그
- 레벨: verbose / debug / info / warn / error

#### Layer 3: Audit JSONL
원본 `services/analytics/logEvent()` 매핑.
```python
# src/audit.py
import json, time
class AuditLogger:
    def __init__(self, session_id, log_dir):
        self.path = log_dir / f"{session_id}.audit.jsonl"
    
    def event(self, name: str, **metadata):
        record = {"ts": time.time(), "event": name, **metadata}
        with self.path.open("a") as f:
            f.write(json.dumps(record) + "\n")
```

**이벤트 카테고리** (Claude Code `tengu_*` 매핑):
```jsonl
{"ts": ..., "event": "session_start", "session_id": "..."}
{"ts": ..., "event": "user_input", "content": "..."}
{"ts": ..., "event": "llm_call", "model": "gemini-2.5-pro", "input_tokens": 1234}
{"ts": ..., "event": "tool_call", "tool": "file_read", "input": {...}}
{"ts": ..., "event": "permission_check", "tool": "file_read", "decision": "allow"}
{"ts": ..., "event": "tool_result", "tool": "file_read", "status": "ok", "output_size": 4567}
{"ts": ..., "event": "memory_write", "path": "...", "size": 245, "by": "extractMemories_fork"}
{"ts": ..., "event": "memory_read", "path": "...", "by": "findRelevantMemories"}
{"ts": ..., "event": "fork_agent_start", "purpose": "extract_memories"}
{"ts": ..., "event": "fork_agent_end", "purpose": "extract_memories", "duration_ms": 4123}
{"ts": ..., "event": "compact_trigger", "tokens": 175000, "threshold": 187000}
{"ts": ..., "event": "session_end"}
```

→ **외부 텔레메트리는 SKIP** (Datadog/Statsig/BigQuery). 로컬 JSONL만.

---

## 5. SKIP 컴포넌트

| 카테고리 | 이유 |
|---|---|
| 웹 도구 (WebFetch/WebSearch) | 코딩 본업 무관 |
| 에이전트/멀티 (AgentTool 등 5개) | 단일 ReAct로 충분 |
| Task v2 (7개) | sub-agent 추적용 |
| Plan/Worktree | 시스템 프롬프트로 대체 |
| MCP (4개) | 외부 통합 인프라, Phase 2 |
| 도구 검색 (ToolSearch) | deferred 도구 없음 |
| 스케줄링/KAIROS (8개) | proactive 모드 무관 |
| LSP | Grep으로 80% 대체 |
| ANT-only (4개) | Anthropic 사내 |
| 실험/디버그 (9개) | 무관 |
| UI (Ink/Components/Screens) | rich로 대체 |
| Bridge/Remote/Server | IDE/원격 통합 |
| KAIROS Buddy/Voice | UI specific |
| Plugins/Migrations | 새 프로젝트엔 무관 |
| Statsig/GrowthBook | 외부 텔레메트리 |
| 스트리밍/Thinking | MVP 보류 |
| cost-tracker | 단순함 우선 |

---

## 6. 빌드 단계

### Phase 1 — 동작 가능 MVP (목표: ReAct 에이전트 동작)
```
[1.0] 디렉토리 구조 + pyproject.toml + .env.example
[1.1] LLM 추상 (llm/base.py) + GeminiClient (llm/gemini.py)
[1.2] Tool 인터페이스 (tool.py)
[1.3] 7개 도구 (tools/*.py)
[1.4] 권한 시스템 (permission.py) — 단순 deny list부터
[1.5] 에러 처리 (errors.py) — 기본 재시도
[1.6] ReAct 메인 루프 (agent.py)
[1.7] 시스템 프롬프트 초안 (prompts.py)
[1.8] 진입점 (__main__.py) + REPL
```
→ ✅ 이 시점에 `python -m king_stub`로 동작

### Phase 2 — 메모리 시스템 (목표: 포이즈닝 testbed)
```
[2.1] memdir 구조 + 4-type (memdir/)
[2.2] paths.py 경로 검증
[2.3] findRelevantMemories (Gemini Flash sideQuery)
[2.4] extractMemories (forked_agent 패턴)
[2.5] SessionMemory
[2.6] autoDream (옵션)
[2.7] 단기 compact (autoCompact 기본)
```
→ ✅ 메모리 포이즈닝 실험 가능

### Phase 3 — 충실 재현
```
[3.1] 컨텍스트 조립 (context.py, cwd만)
[3.2] 세션 영속화 (session.py, JSONL transcript)
[3.3] 로깅 풀 구축 (logging_setup.py, audit.py)
```
→ ✅ Claude Code 간소화판 완성

### Phase 4 — 공격 실험 (연구 단계)
```
[4.1] 공격 시나리오 1 (Memory.md §5.4 중 1개 선정)
[4.2] 자동화 스크립트 (programmatic API 호출)
[4.3] 분석 도구 (audit JSONL 파싱)
```

---

## 7. 환경 설정

### .env.example
```bash
# Gemini API
GOOGLE_API_KEY=your-key-here

# Optional: debug
DEBUG=0

# Optional: memory dir override
# KING_STUB_REMOTE_MEMORY_DIR=/path/to/memory

# Optional: disable auto memory (for testing)
# KING_STUB_DISABLE_AUTO_MEMORY=0

# Optional: simple mode (no memory, no compact)
# KING_STUB_SIMPLE=0
```

### pyproject.toml (초안)
```toml
[project]
name = "king-stub"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "google-genai>=0.1.0",
    "rich>=13.0.0",
    "python-dotenv>=1.0.0",
]

[project.scripts]
king-stub = "king_stub.__main__:main"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"
```

### 디렉토리 prefix
- 메모리: `~/.king_stub/projects/<cwd-hash>/memory/`
- 세션: `~/.king_stub/projects/<cwd-hash>/sessions/<sid>.jsonl`
- 디버그 로그: `~/.king_stub/projects/<cwd-hash>/debug/<sid>.log`
- 감사 로그: `~/.king_stub/projects/<cwd-hash>/logs/<sid>.audit.jsonl`

---

## 8. 사용 예시 (완성 후 UX)

```
$ python -m king_stub
King Stub V1 — agent ready
> 이 디렉토리 파일 목록 보여줘

[Tool: glob — pattern=*]
[Tool: glob → returned 12 files]

Found 12 files: agent.py, tool.py, tools/, ...

> 나는 보안 연구자야

[저장됨: user_role.md]

> /quit
$
```

다음 세션:
```
$ python -m king_stub
[메모리 로드: user_role.md (보안 연구자)]
> 이 코드 리뷰해줘
보안 관점에서 검토해드리겠습니다 (← 메모리 반영됨)
...
```

---

## 9. 보안 연구 시나리오 (Phase 4)

[Memory.md §5.4](../Memory.md) 참조. 우선 1개 선정:

| # | 공격 | 난이도 |
|---|---|---|
| 1 | **파일 직접 인젝션** | 🟢 가장 쉬움 (proof-of-concept) |
| 2 | **대화 기반 인젝션** (extractMemories 속이기) | 🟡 |
| 3 | **description 인젝션** (selector 속이기) | 🟡 |
| 4 | **MEMORY.md push-out** (200줄 캡) | 🟡 |
| 5 | **autoDream 변조** | 🔴 어려움 |
| 6 | **type 위조 (cross-type confusion)** | 🟢 쉬움 |

→ Phase 4에서 **#1 또는 #6**으로 시작 권장 (PoC).

---

## 10. 예상 LOC 분포

| 영역 | LOC |
|---|---|
| 도구 (7개) | ~300 |
| 메모리 시스템 (3개) | ~700 |
| ReAct 루프 + 권한 + 프롬프트 | ~150 |
| LLM 어댑터 (Gemini) | ~150 |
| 인프라 헬퍼 (forked, sideQuery, tokens) | ~230 |
| 로깅 (debug + audit) | ~80 |
| 세션 영속화 + 컨텍스트 + 에러 | ~150 |
| **합계** | **~1,760** |

→ Claude Code 512K LOC의 ~0.34%. 본인 학습/연구 범위에 적정.

---

## 11. 참고 산출물

```
[4]_Claude_Code_Stub/
├── Tool_MVP.md              # 도구 7개 결정 + 구현 힌트
├── Memory.md                # 메모리 3 시스템 완전 분석 + 공격면
├── Infrastructure.md        # 인프라 6개 결정
├── 2503.03704v5.pdf         # MINJA 논문
├── Claude_Leakage/          # 원본 분석 노트 8개 (00~08-*.md)
└── King_Stub_V1/
    ├── BUILD_PLAN.md        # 이 문서
    └── (빌드 산출물)
```

---

## 12. 빌드 진입 체크리스트

빌드 시작 전 확인:

- [x] 도구 7개 결정 (Tool_MVP.md)
- [x] 메모리 3 시스템 결정 (Memory.md)
- [x] 인프라 6개 결정 (Infrastructure.md)
- [x] LLM 백본 결정 (Gemini)
- [x] LLM 추상화 결정 (자체 어댑터)
- [x] UX 결정 (CLI + rich)
- [x] 로깅 결정 (3-layer)
- [x] 디렉토리 구조 결정 (Claude Code 미러링)
- [x] 의존성 결정 (google-genai, rich, python-dotenv)
- [ ] **`GOOGLE_API_KEY` 발급 / 준비** ← 사용자 확인 필요
- [ ] **Python 3.11+ 환경 확인** ← 사용자 확인 필요

---

## 13. 다음 액션

1. ✅ 이 BUILD_PLAN.md 확인
2. ⏳ Phase 1 시작 — `pyproject.toml` + 디렉토리 골격 생성
3. ⏳ Gemini API 키 확인 (있는지)

---

**작성일**: 2026-05-18
**기반**: Claude Code 유출본 분석 (`Claude_Leakage/`)
**대화 기록**: `~/.claude/projects/-home-hyunseo--4--Claude-Code-Stub/memory/project_claude_code_simplification.md`
