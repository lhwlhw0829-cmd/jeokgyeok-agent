"""모델 연결.

이 프로젝트의 LLM은 두 곳에서만 쓰인다. 요건 추출(extract)과 Deep Agent의
계획·문장화(agent)다. 판정은 LLM을 부르지 않는다. 기본 모델은 학교 AI 게이트웨이
(OpenAI 호환)를 쓰고, 오프라인 재현을 위해 호출 결과를 캐시로 고정한다.
"""

from __future__ import annotations

import os
from pathlib import Path

from langchain_openai import ChatOpenAI

DEFAULT_MODELS = {
    # 역할: 모델. 비용은 README의 표를 따른다.
    "extract": "claude-sonnet-5",
    "agent": "claude-sonnet-5",
}

#: USD / 1M tokens (게이트웨이 /models 응답 기준)
PRICES = {
    "claude-sonnet-5": (2.0, 10.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-5-5": (0.1, 0.5),
    "gpt-6-luna": (0.1, 0.5),
    "gpt-6.1-terra": (1.0, 5.0),
}


def load_env(*paths: str | Path) -> None:
    """간단한 .env 로더. 이미 설정된 환경변수는 건드리지 않는다."""
    for path in paths:
        p = Path(path)
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def base_url() -> str:
    for key in ("JEK_BASE_URL", "BAZE_BASE_URL", "OPENAI_BASE_URL"):
        if os.environ.get(key):
            return os.environ[key]
    raise RuntimeError("모델 게이트웨이 주소가 없다. .env의 BAZE_BASE_URL 또는 JEK_BASE_URL을 설정한다.")


def api_key() -> str:
    for key in ("JEK_API_KEY", "BAZE_API_KEY", "OPENAI_API_KEY"):
        if os.environ.get(key):
            return os.environ[key]
    raise RuntimeError("모델 API 키가 없다. .env의 BAZE_API_KEY 또는 JEK_API_KEY를 설정한다.")


def model_name(role: str) -> str:
    return os.environ.get(f"JEK_MODEL_{role.upper()}", DEFAULT_MODELS.get(role, DEFAULT_MODELS["agent"]))


def build_chat_model(role: str = "agent", temperature: float = 0.0, **kwargs) -> ChatOpenAI:
    return ChatOpenAI(
        model=model_name(role),
        base_url=base_url(),
        api_key=api_key(),
        temperature=temperature,
        max_retries=2,
        timeout=90,
        **kwargs,
    )


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    pin, pout = PRICES.get(model, (0.0, 0.0))
    return round(input_tokens / 1_000_000 * pin + output_tokens / 1_000_000 * pout, 6)


def usage_of(message) -> tuple[int, int]:
    meta = getattr(message, "usage_metadata", None) or {}
    return int(meta.get("input_tokens", 0)), int(meta.get("output_tokens", 0))
