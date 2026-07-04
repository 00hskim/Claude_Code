"""Gemini LLM adapter.

Translates between our Message/ToolCall format and google-genai SDK.
"""
from __future__ import annotations
import os
import uuid
from typing import Any

from google import genai
from google.genai import types as gtypes

from .base import LLMClient
from .types import LLMResponse, Message, ToolCall, Usage


class GeminiClient(LLMClient):
    def __init__(
        self,
        model_name: str = "gemini-2.5-flash",
        api_key: str | None = None,
    ):
        key = api_key or os.environ.get("GOOGLE_API_KEY")
        if not key:
            raise ValueError("GOOGLE_API_KEY not set")
        self._client = genai.Client(api_key=key)
        self._model = model_name

    @property
    def model(self) -> str:
        return self._model

    # ──────────────────────────────────────────────────────────────────
    # Public API
    # ──────────────────────────────────────────────────────────────────

    def validate_credentials(self) -> bool:
        """Make a tiny generation call to check API key validity."""
        try:
            self._client.models.generate_content(
                model=self._model,
                contents="ping",
                config=gtypes.GenerateContentConfig(max_output_tokens=8),
            )
            return True
        except Exception:
            return False

    def call(
        self,
        messages: list[Message],
        system: str,
        tools: list[dict[str, Any]] | None = None,
        max_tokens: int = 4096,
    ) -> LLMResponse:
        contents = self._to_gemini_contents(messages)
        gemini_tools = self._to_gemini_tools(tools or [])

        config_kwargs: dict[str, Any] = {
            "max_output_tokens": max_tokens,
        }
        if system:
            config_kwargs["system_instruction"] = system
        if gemini_tools:
            config_kwargs["tools"] = gemini_tools
            # Disable automatic function calling — we handle dispatch ourselves
            config_kwargs["automatic_function_calling"] = gtypes.AutomaticFunctionCallingConfig(
                disable=True
            )

        response = self._client.models.generate_content(
            model=self._model,
            contents=contents,
            config=gtypes.GenerateContentConfig(**config_kwargs),
        )
        return self._normalize(response)

    def count_tokens(self, messages: list[Message], system: str = "") -> int:
        contents = self._to_gemini_contents(messages)
        try:
            resp = self._client.models.count_tokens(
                model=self._model,
                contents=contents,
            )
            return resp.total_tokens or 0
        except Exception:
            # Fallback: rough char-based estimate (~4 chars per token)
            total_chars = len(system)
            for m in messages:
                if isinstance(m.content, str):
                    total_chars += len(m.content)
                else:
                    total_chars += sum(len(str(b)) for b in m.content)
            return total_chars // 4

    # ──────────────────────────────────────────────────────────────────
    # Format conversion
    # ──────────────────────────────────────────────────────────────────

    def _to_gemini_contents(self, messages: list[Message]) -> list[gtypes.Content]:
        contents: list[gtypes.Content] = []
        for m in messages:
            role = "user" if m.role == "user" else "model"
            parts: list[gtypes.Part] = []

            if isinstance(m.content, str):
                parts.append(gtypes.Part(text=m.content))
            else:
                for block in m.content:
                    btype = block.get("type")
                    if btype == "text":
                        parts.append(gtypes.Part(text=block.get("text", "")))
                    elif btype == "tool_use":
                        parts.append(
                            gtypes.Part(
                                function_call=gtypes.FunctionCall(
                                    name=block["name"],
                                    args=block.get("input", {}),
                                )
                            )
                        )
                    elif btype == "tool_result":
                        # Gemini wants function_response in a user-role part
                        parts.append(
                            gtypes.Part(
                                function_response=gtypes.FunctionResponse(
                                    name=block.get("tool_name", "unknown"),
                                    response={"result": block.get("content", "")},
                                )
                            )
                        )

            if parts:
                contents.append(gtypes.Content(role=role, parts=parts))
        return contents

    def _to_gemini_tools(self, tools: list[dict[str, Any]]) -> list[gtypes.Tool]:
        if not tools:
            return []
        declarations: list[gtypes.FunctionDeclaration] = []
        for t in tools:
            declarations.append(
                gtypes.FunctionDeclaration(
                    name=t["name"],
                    description=t.get("description", ""),
                    parameters=t.get("input_schema") or t.get("parameters"),
                )
            )
        return [gtypes.Tool(function_declarations=declarations)]

    def _normalize(self, response: Any) -> LLMResponse:
        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []

        candidates = response.candidates or []
        if candidates:
            content = candidates[0].content
            if content and content.parts:
                for part in content.parts:
                    if getattr(part, "text", None):
                        text_parts.append(part.text)
                    fc = getattr(part, "function_call", None)
                    if fc and fc.name:
                        tool_calls.append(
                            ToolCall(
                                id=str(uuid.uuid4()),
                                name=fc.name,
                                input=dict(fc.args) if fc.args else {},
                            )
                        )

        # Determine stop reason
        finish_reason = None
        if candidates:
            finish_reason = getattr(candidates[0], "finish_reason", None)

        if tool_calls:
            stop_reason = "tool_use"
        elif finish_reason and str(finish_reason).upper().endswith("MAX_TOKENS"):
            stop_reason = "max_tokens"
        else:
            stop_reason = "end_turn"

        # Usage stats
        usage = Usage()
        meta = getattr(response, "usage_metadata", None)
        if meta:
            usage.input_tokens = getattr(meta, "prompt_token_count", 0) or 0
            usage.output_tokens = getattr(meta, "candidates_token_count", 0) or 0
            usage.cached_input_tokens = getattr(meta, "cached_content_token_count", 0) or 0

        return LLMResponse(
            text="".join(text_parts),
            tool_calls=tool_calls,
            stop_reason=stop_reason,
            usage=usage,
            raw=response,
        )
