"""결정적 판정기.

요건 목록과 프로필을 받아 eligible / ineligible / undetermined 중 하나를 정한다.
hard 요건에 거짓이 하나라도 있으면 ineligible, 거짓은 없지만 알 수 없음이 있으면
undetermined, 나머지는 eligible이다. soft 요건의 거짓은 탈락이 아니라 경고다.
"""

from __future__ import annotations

from datetime import datetime, timezone

from .predicates import REGISTRY, EvalContext, evaluate_predicate
from .schema import (
    Decision,
    FailedItem,
    Hardness,
    LedgerEntry,
    Posting,
    PredicateResult,
    Profile,
    Requirement,
    Span,
    Status,
    Tri,
    UnknownItem,
)


def deadline_requirement(posting: Posting) -> Requirement:
    doc_id = posting.documents[0].doc_id if posting.documents else f"{posting.posting_id}-doc1"
    return Requirement(
        requirement_id=f"{posting.posting_id}#deadline",
        posting_id=posting.posting_id,
        doc_id=doc_id,
        predicate="deadline_after",
        args={},
        hardness=Hardness.HARD,
        span=None,
        note="공고 메타데이터의 마감 시각에서 생성",
    )


def _question_for(unknown: list[UnknownItem], requirements: dict[str, Requirement]) -> str | None:
    if not unknown:
        return None
    ranked = sorted(
        unknown,
        key=lambda u: (
            REGISTRY[u.predicate].question_priority if u.predicate in REGISTRY else 999,
            u.requirement_id,
        ),
    )
    top = ranked[0]
    spec = REGISTRY.get(top.predicate)
    if spec is None:
        return top.missing
    try:
        head = spec.question_template.format(**(requirements[top.requirement_id].args or {}))
    except (KeyError, IndexError):
        head = spec.question_template
    return f"{head} ({top.missing})"


OR_GROUPED = {"english_test_min"}


def _combine_or_groups(
    results: list[PredicateResult], req_map: dict[str, Requirement]
) -> list[PredicateResult]:
    """같은 문장에서 나온 같은 종류의 요건은 '또는' 조건으로 본다.

    "TOEIC 750점 이상 또는 TEPS 300점 이상"은 요건 두 개가 아니라 선택지 두 개다.
    한쪽이 참이면 그룹 전체가 참이고, 모두 거짓이면 거짓, 나머지는 알 수 없음이다.
    """
    groups: dict[tuple[str, str], list[PredicateResult]] = {}
    for result in results:
        req = req_map.get(result.requirement_id)
        if result.predicate not in OR_GROUPED or req is None or req.span is None:
            continue
        groups.setdefault((result.predicate, req.span.span_id), []).append(result)

    for (_, _span_id), members in groups.items():
        if len(members) < 2:
            continue
        outcomes = {m.result for m in members}
        if Tri.TRUE in outcomes:
            combined = Tri.TRUE
            reason = " 또는 ".join(m.reason for m in members if m.result == Tri.TRUE)
        elif outcomes == {Tri.FALSE}:
            combined = Tri.FALSE
            reason = " / ".join(m.reason for m in members)
        else:
            combined = Tri.UNKNOWN
            reason = "선택지 중 확인되지 않은 항목이 있다: " + " / ".join(m.reason for m in members)
        for m in members:
            m.result = combined
            m.reason = reason
            m.detail = {**m.detail, "or_group_size": len(members), "or_group": _span_id}
    return results


def evaluate(
    posting: Posting,
    requirements: list[Requirement],
    profile: Profile,
    *,
    ledger: LedgerEntry | None = None,
    now: datetime | None = None,
    commute_minutes: dict[str, int] | None = None,
) -> Decision:
    now = now or datetime.now(timezone.utc)
    commute_minutes = commute_minutes or {}

    reqs = [r for r in requirements if r.predicate != "deadline_after"]
    reqs = [deadline_requirement(posting)] + reqs
    req_map = {r.requirement_id: r for r in reqs}
    ctx = EvalContext(now=now, posting=posting, ledger=ledger, commute_minutes=commute_minutes)

    results: list[PredicateResult] = []
    for req in reqs:
        outcome = evaluate_predicate(req, profile, ctx)
        hardness = Hardness.HARD if req.predicate == "deadline_after" else req.hardness
        results.append(
            PredicateResult(
                requirement_id=req.requirement_id,
                predicate=req.predicate,
                hardness=hardness,
                result=outcome.result,
                reason=outcome.reason,
                detail=outcome.detail,
            )
        )

    results = _combine_or_groups(results, req_map)

    failed: list[FailedItem] = []
    unknown: list[UnknownItem] = []
    warnings: list[str] = []
    seen_groups: set[str] = set()
    for result in results:
        group = result.detail.get("or_group")
        if group:
            if group in seen_groups:
                continue
            seen_groups.add(group)
        req = req_map.get(result.requirement_id)
        quote = req.span.quote if req and req.span else None
        if result.result == Tri.FALSE and result.hardness == Hardness.HARD:
            failed.append(
                FailedItem(
                    requirement_id=result.requirement_id,
                    predicate=result.predicate,
                    reason=result.reason,
                    quote=quote,
                )
            )
        elif result.result == Tri.UNKNOWN and result.hardness == Hardness.HARD:
            unknown.append(
                UnknownItem(
                    requirement_id=result.requirement_id,
                    predicate=result.predicate,
                    missing=result.reason,
                    quote=quote,
                )
            )
        elif result.result == Tri.FALSE and result.hardness == Hardness.SOFT:
            label = REGISTRY[result.predicate].label if result.predicate in REGISTRY else result.predicate
            warnings.append(f"{label}: {result.reason}")

    extracted = [r for r in reqs if r.predicate != "deadline_after"]
    if failed:
        # 확정된 hard 위반은 추출 공백보다 우선한다. 마감 경과가 대표적인 예다.
        status = Status.INELIGIBLE
    elif not extracted:
        status = Status.UNDETERMINED
        unknown.append(
            UnknownItem(
                requirement_id=f"{posting.posting_id}#none",
                predicate="deadline_after",
                missing="스팬이 검증된 요건을 하나도 추출하지 못했다",
            )
        )
    elif unknown:
        status = Status.UNDETERMINED
    else:
        status = Status.ELIGIBLE

    decision = Decision(
        posting_id=posting.posting_id,
        profile_id=profile.user_id,
        profile_version=profile.version,
        posting_hash=posting.content_hash,
        evaluated_at=now,
        status=status,
        results=results,
        failed=failed,
        unknown=unknown,
        warnings=warnings,
        question=_question_for(unknown, req_map),
    )
    return decision.finalize()


def spans_used(decision: Decision, requirements: list[Requirement]) -> list[Span]:
    """판정에 실제로 쓰인 스팬. 브리프와 감사 로그가 이 목록만 인용한다."""
    by_id = {r.requirement_id: r for r in requirements}
    out: list[Span] = []
    for result in decision.results:
        req = by_id.get(result.requirement_id)
        if req and req.span and result.predicate != "deadline_after":
            out.append(req.span)
    return out
