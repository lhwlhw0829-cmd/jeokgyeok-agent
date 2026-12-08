"""실행 추적.

LangSmith 없이도 같은 정보를 남긴다. 도구 호출, 모델 호출, 토큰 사용량을 실행 단위
JSONL에 기록하므로 제출물의 실행 기록과 비용 계산이 이 파일 하나에서 나온다.
"""

from __future__ import annotations

import time
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

from .llm import estimate_cost, model_name


class AuditCallback(BaseCallbackHandler):
    def __init__(self, ctx) -> None:
        self.ctx = ctx
        self._starts: dict[str, float] = {}
        self.tool_calls: list[dict[str, Any]] = []
        self.input_tokens = 0
        self.output_tokens = 0
        self.model_calls = 0

    # -- 도구 -----------------------------------------------------------
    def on_tool_start(self, serialized: dict[str, Any], input_str: str, **kwargs: Any) -> None:
        name = (serialized or {}).get("name") or kwargs.get("name") or "tool"
        run_id = str(kwargs.get("run_id", name))
        self._starts[run_id] = time.perf_counter()

    def on_tool_end(self, output: Any, **kwargs: Any) -> None:
        run_id = str(kwargs.get("run_id"))
        started = self._starts.pop(run_id, None)
        ms = int((time.perf_counter() - started) * 1000) if started else 0
        name = kwargs.get("name") or "tool"
        text = getattr(output, "content", output)
        if not isinstance(text, str):
            text = str(text)
        row = {"name": name, "ms": ms, "output": text[:300]}
        self.tool_calls.append(row)
        self.ctx.audit.write("tool_end", tool=name, ms=ms, output=text[:600])

    def on_tool_error(self, error: BaseException, **kwargs: Any) -> None:
        self.ctx.audit.write("tool_error", tool=kwargs.get("name"), error=str(error)[:300])

    # -- 모델 -----------------------------------------------------------
    def on_chat_model_end(self, response: Any, **kwargs: Any) -> None:
        message = getattr(response, "generations", None)
        usage = None
        if message:
            try:
                usage = message[0][0].message.usage_metadata
            except Exception:
                usage = None
        if not usage:
            usage = getattr(response, "usage_metadata", None)
        if usage:
            self.input_tokens += int(usage.get("input_tokens", 0) or 0)
            self.output_tokens += int(usage.get("output_tokens", 0) or 0)
        self.model_calls += 1
        self.ctx.audit.write("model_end", model=model_name("agent"), usage=usage)

    # -- 요약 -----------------------------------------------------------
    def summary(self) -> dict[str, Any]:
        return {
            "tool_calls": self.tool_calls,
            "model_calls": self.model_calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "usd": estimate_cost(model_name("agent"), self.input_tokens, self.output_tokens),
        }
