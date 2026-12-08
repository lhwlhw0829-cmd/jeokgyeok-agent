"""요건 추출.

LLM이 하는 일은 하나다. 공고 원문에서 자격 요건 문장을 찾아, 술어 목록 중
하나로 옮기고, 그 문장을 그대로 인용하는 것. 인용이 원문에서 확인되지 않으면
그 요건은 버린다. 버린 개수는 남겨서 추출 정확도를 따로 보고한다.

호출 결과는 content_hash 기준으로 캐시에 고정한다. 같은 공고를 다시 처리할 때
LLM을 부르지 않으므로 판정이 흔들릴 여지가 없고 비용도 0이다.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from .llm import build_chat_model, estimate_cost, model_name, usage_of
from .predicates import CATALOG, REGISTRY, validate_args
from .schema import Hardness, Posting, Requirement, Span
from .spans import locate, verify

EXTRACTOR_VERSION = "extract-v1"

SYSTEM_PROMPT = """\
너는 한국어 공고문에서 지원 자격 요건을 추출하는 도구다. 대상 문서는 대학 편입 모집요강,
공모전·대외활동 공고, 청약·주거 공고, 장학금 공고다.

아래 술어 목록에 있는 것만 사용한다. 목록에 없는 요건은 내지 않는다.

{catalog}

지켜야 할 규칙:
1. quote에는 근거가 된 원문 문장을 공고문에 적힌 그대로 옮긴다. 요약하거나 다듬지 않는다.
   숫자와 조사까지 원문과 같아야 하며, 확인되지 않는 인용은 폐기된다.
2. args의 값은 원문에 적힌 숫자·목록을 그대로 옮긴다. 계산하거나 추정하지 않는다.
3. 자격 요건이 아닌 것은 내지 않는다. 모집단위와 모집 인원, 전형 단계, 일정 안내, 제출 방법,
   문의처, 시상 내역은 요건이 아니다. 단, 제출서류 목록은 docs_required로 낸다.
   모집단위에 적힌 "3학년 편입"은 지원 자격이 아니라 모집 학년이므로 academic_year_in으로 내지 않는다.
4. args의 값은 원문에 적힌 숫자·목록을 그대로 옮긴다. 계산하거나 추정하지 않는다.
   academic_year_in의 allowed에는 정수만, exam_type_not_in의 types에는 정해진 코드만 넣는다.
4. 문장이 모호해서 참·거짓을 가를 수 없으면 내지 않는다. 근거 문장이 없으면 내지 않는다.
5. hardness는 자격을 결정하는 요건이면 hard, 선호·권고 수준이면 soft로 둔다.
   마감일은 시스템이 메타데이터에서 읽으므로 내지 않는다.
6. 하나의 문장에 요건이 둘 이상이면 나누어 각각 낸다.
7. 전형 방법은 exam_type_not_in으로 낸다. 전형 방식과 코드의 대응은 다음과 같다.
   - "공인영어성적 100%", "TOEIC 800점 이상"처럼 한 가지 시험 성적으로만 선발하면 types=["english_only"]
   - "필답고사 100%", "전공필기", "논술"이 있으면 types=["written_exam"]
   - "서류평가"는 document, "면접"은 interview, "실기"는 practical, "포트폴리오"는 portfolio
   전형 방법에 여러 방식이 섞여 있으면 해당 코드를 모두 넣는다.
8. 공급 지역이나 활동 지역이 적혀 있으면 region_in으로 낸다.
9. \"N학년 이상 수료\"처럼 학년의 하한을 정하면 academic_year_min을 쓴다. academic_year_in은
   특정 학년만 지원할 수 있을 때만 쓴다.
10. enrollment_in은 "재학생만 지원 가능", "휴학생 제외"처럼 현재 재학 상태 자체를 제한할 때만 낸다.
   "2학년 이상 수료(예정)"은 학년·이수 요건이지 재학 상태 요건이 아니다.
"""


class Candidate(BaseModel):
    predicate: str = Field(description="술어 목록의 predicate 이름")
    args: dict[str, Any] = Field(default_factory=dict, description="술어 인자")
    hardness: Literal["hard", "soft"] = "hard"
    quote: str = Field(description="근거가 된 원문 문장 그대로")
    note: str = ""


class Envelope(BaseModel):
    requirements: list[Candidate] = Field(default_factory=list)


def _catalog_text() -> str:
    lines = []
    for item in CATALOG:
        args = ", ".join(f"{k}: {v}" for k, v in item["args"].items()) or "없음"
        lines.append(f"- {item['predicate']} ({item['label']}): args({args})")
    return "\n".join(lines)


def finalize(
    posting: Posting,
    candidates: list[Candidate],
) -> tuple[list[Requirement], list[dict[str, Any]]]:
    """후보를 검증해 Requirement로 만든다. 인용이 원문에 없으면 버린다."""
    doc_id = posting.documents[0].doc_id if posting.documents else f"{posting.posting_id}-doc1"
    accepted: list[Requirement] = []
    dropped: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    for cand in candidates:
        if cand.predicate not in REGISTRY:
            dropped.append({"reason": "unknown_predicate", "candidate": cand.model_dump()})
            continue
        args = validate_args(cand.predicate, dict(cand.args))
        if args is None:
            dropped.append({"reason": "invalid_args", "candidate": cand.model_dump()})
            continue
        span: Span | None = locate(posting.text, cand.quote, doc_id)
        if span is None:
            dropped.append({"reason": "span_not_found", "candidate": cand.model_dump()})
            continue
        key = (cand.predicate, json.dumps(args, sort_keys=True, ensure_ascii=False))
        if key in seen:
            dropped.append({"reason": "duplicate", "candidate": cand.model_dump()})
            continue
        seen.add(key)
        accepted.append(
            Requirement(
                requirement_id=f"{posting.posting_id}#r{len(accepted) + 1:02d}",
                posting_id=posting.posting_id,
                doc_id=doc_id,
                predicate=cand.predicate,
                args=args,
                hardness=Hardness.SOFT if cand.predicate == "docs_required" else Hardness(cand.hardness),
                span=span,
                note=cand.note,
            )
        )
    return accepted, dropped


def parse_json_block(text: str) -> Any:
    """모델 응답에서 JSON만 떼어낸다. 코드펜스나 앞뒤 설명을 허용한다."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("```")[1] if "```" in stripped[3:] else stripped[3:]
        if stripped.lstrip().startswith("json"):
            stripped = stripped.lstrip()[4:]
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start >= 0 and end > start:
        return json.loads(stripped[start : end + 1])
    raise ValueError("응답에 JSON 객체가 없다")


def extract_live(posting: Posting, role: str = "extract") -> dict[str, Any]:
    """LLM으로 추출한다. 결과를 캐시에 쓸 수 있는 dict로 돌려준다.

    구조화 출력 API를 강제하지 않고 JSON 텍스트를 받는다. 게이트웨이와 모델 조합에
    따라 스키마 강제가 실패하기 때문이고, 어차피 인자 검증과 스팬 검증이 뒤에서
    다시 걸러 내므로 안전성은 그쪽에서 확보된다.
    """
    llm = build_chat_model(role)
    messages = [
        ("system", SYSTEM_PROMPT.format(catalog=_catalog_text())),
        (
            "human",
            f"제목: {posting.title}\n분류: {posting.category}\n\n원문:\n{posting.text}\n\n"
            '위 공고에서 자격 요건을 추출해 {"requirements": [...]} 형식의 JSON만 출력한다.',
        ),
    ]
    message = llm.invoke(messages)
    content = message.content if isinstance(message.content, str) else "".join(
        part.get("text", "") if isinstance(part, dict) else str(part) for part in message.content
    )
    payload = parse_json_block(content)
    if isinstance(payload, list):
        payload = {"requirements": payload}
    raw_items = payload.get("requirements", [])
    candidates: list[Candidate] = []
    schema_errors: list[dict[str, Any]] = []
    for item in raw_items:
        try:
            candidates.append(Candidate.model_validate(item))
        except Exception as exc:
            schema_errors.append({"reason": "schema_error", "item": item, "error": str(exc)[:200]})

    input_tokens, output_tokens = usage_of(message)
    model = model_name(role)
    return {
        "posting_id": posting.posting_id,
        "content_hash": posting.content_hash,
        "model": model,
        "extractor_version": EXTRACTOR_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "candidates": [c.model_dump() for c in candidates],
        "schema_errors": schema_errors,
        "usage": {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "usd": estimate_cost(model, input_tokens, output_tokens),
        },
    }


def cache_path(cache_dir: str | Path, posting: Posting) -> Path:
    return Path(cache_dir) / f"{posting.content_hash[:12]}.json"


def requirements_from_record(
    posting: Posting, record: dict[str, Any]
) -> tuple[list[Requirement], list[dict[str, Any]]]:
    candidates = [Candidate.model_validate(c) for c in record.get("candidates", [])]
    reqs, dropped = finalize(posting, candidates)
    # 캐시가 오래되어 원문이 바뀐 경우 스팬 검증에서 걸러진다.
    for req in reqs:
        if req.span and not verify(posting.text, req.span):
            dropped.append({"reason": "stale_span", "requirement": req.requirement_id})
    reqs = [r for r in reqs if r.span and verify(posting.text, r.span)]
    for i, req in enumerate(reqs, start=1):
        req.requirement_id = f"{posting.posting_id}#r{i:02d}"
    return reqs, dropped


def load_or_extract(
    posting: Posting,
    cache_dir: str | Path,
    *,
    live: bool = False,
    save: bool = True,
) -> dict[str, Any]:
    """캐시를 우선 사용하고, 없거나 live=True면 LLM을 부른다."""
    path = cache_path(cache_dir, posting)
    if path.exists() and not live:
        return json.loads(path.read_text(encoding="utf-8"))
    record = extract_live(posting)
    if save:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return record


def extract_requirements(
    posting: Posting,
    cache_dir: str | Path,
    *,
    live: bool = False,
) -> tuple[list[Requirement], list[dict[str, Any]], dict[str, Any]]:
    record = load_or_extract(posting, cache_dir, live=live)
    reqs, dropped = requirements_from_record(posting, record)
    usage = record.get("usage", {})
    return reqs, dropped, usage
