"""원문 스팬 계산.

LLM이 낸 인용문은 좌표가 아니라 문자열이다. 이 모듈이 그 문자열을 원문에서
찾아 문자 오프셋으로 바꾸고, 찾지 못하면 스팬을 만들지 않는다. 좌표가 없으면
판정 근거로 쓸 수 없고, 근거 없는 판정은 출력하지 않는다는 것이 P1이다.
"""

from __future__ import annotations

from .schema import Span


def normalize_with_map(text: str) -> tuple[str, list[int]]:
    """연속 공백을 하나로 줄인 문자열과, 그 위치에 대응하는 원문 인덱스."""
    out: list[str] = []
    pos: list[int] = []
    prev_space = False
    for i, ch in enumerate(text):
        if ch.isspace():
            if prev_space:
                continue
            out.append(" ")
            pos.append(i)
            prev_space = True
        else:
            out.append(ch)
            pos.append(i)
            prev_space = False
    return "".join(out), pos


def locate(text: str, quote: str, doc_id: str) -> Span | None:
    """quote를 원문에서 찾아 스팬으로 만든다. 없으면 None."""
    if not quote or not quote.strip():
        return None
    norm_text, pos = normalize_with_map(text)
    norm_quote, _ = normalize_with_map(quote.strip())
    idx = norm_text.find(norm_quote)
    if idx < 0:
        return None
    start = pos[idx]
    end = pos[idx + len(norm_quote) - 1] + 1
    return Span(
        doc_id=doc_id,
        char_start=start,
        char_end=end,
        quote=text[start:end],
        verified=True,
    )


def verify(text: str, span: Span) -> bool:
    """저장된 스팬이 현재 원문과 여전히 일치하는지 확인한다."""
    if span.char_start < 0 or span.char_end > len(text):
        return False
    return text[span.char_start:span.char_end] == span.quote


def context_window(text: str, span: Span, pad: int = 120) -> str:
    lo = max(0, span.char_start - pad)
    hi = min(len(text), span.char_end + pad)
    prefix = "…" if lo > 0 else ""
    suffix = "…" if hi < len(text) else ""
    return f"{prefix}{text[lo:hi]}{suffix}"
