"""결정 브리프.

판정이 끝난 건에 대해 사람이 바로 쓸 수 있는 결과를 만든다. 근거 인용, 서류 목록,
일정 초안이 한 장에 들어간다. 모든 문장은 판정 결과와 스팬에서만 나온다.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from .schema import KST
from .schema import (
    ActionItem,
    ActionPlan,
    Decision,
    Posting,
    Profile,
    Requirement,
    Status,
)

STATUS_LABEL = {
    Status.ELIGIBLE: "가능",
    Status.INELIGIBLE: "불가",
    Status.UNDETERMINED: "판정 보류",
}

DEFAULT_PREP_OFFSETS = {
    "transfer": [("필답·면접 대비 계획", 7, 120), ("지원서·자기소개서 초안", 3, 90)],
    "contest": [("기획서 초안", 5, 90), ("제출물 최종 점검", 2, 45)],
    "housing": [("소득·자산 증빙 준비", 5, 60), ("신청서 작성", 2, 45)],
    "scholarship": [("증빙서류 발급", 4, 40), ("신청서 작성", 2, 40)],
    "job": [("포트폴리오 정리", 7, 120), ("지원서 작성", 3, 90)],
}


def _kst(dt: datetime) -> str:
    return dt.astimezone(KST).strftime("%Y-%m-%d %H:%M")


def required_docs(requirements: list[Requirement]) -> list[str]:
    for req in requirements:
        if req.predicate == "docs_required":
            return list(req.args.get("docs") or [])
    return []


def build_plan(
    posting: Posting,
    decision: Decision,
    requirements: list[Requirement],
    profile: Profile,
    now: datetime,
) -> ActionPlan:
    plan = ActionPlan(posting_id=posting.posting_id)
    if decision.status == Status.INELIGIBLE or posting.deadline is None:
        return plan

    deadline = posting.deadline
    docs = required_docs(requirements)
    have = set(profile.get("documents_ready") or [])
    doc_due = (deadline - timedelta(days=3)).date()
    for doc in docs:
        plan.items.append(
            ActionItem(
                what=f"서류 준비: {doc}",
                due=doc_due,
                effort_min=20,
                blocking=doc not in have,
                docs=[doc],
            )
        )

    offsets = DEFAULT_PREP_OFFSETS.get(posting.category, [("준비", 5, 60)])
    for what, days_before, effort in offsets:
        due = deadline - timedelta(days=days_before)
        if due <= now:
            due = now + timedelta(days=1)
        plan.items.append(ActionItem(what=what, due=due.date(), effort_min=effort, blocking=False))

    plan.items.append(
        ActionItem(what="제출", due=deadline.date(), effort_min=20, blocking=True)
    )

    # 일정 초안: 마감 전 저녁 20:00~21:30, 고정 일정과 겹치면 다음 날로 민다.
    blocks: list[dict] = []
    for item in plan.items[:-1]:
        if item.due is None:
            continue
        start = datetime.combine(item.due, datetime.min.time(), tzinfo=KST) - timedelta(days=1)
        start = start.replace(hour=20, minute=0)
        if start <= now:
            start = (now + timedelta(days=1)).replace(hour=20, minute=0, second=0, microsecond=0)
        end = start + timedelta(minutes=max(45, min(item.effort_min, 120)))
        taken = [(b["start"], b["end"]) for b in blocks]
        for _ in range(6):
            clash = any(s.fixed and s.start < end and start < s.end for s in profile.schedule)
            overlap = any(isinstance(bs, str) and isinstance(be, str) and
                          datetime.fromisoformat(bs) < end and start < datetime.fromisoformat(be)
                          for bs, be in taken)
            if not clash and not overlap:
                break
            start = start + timedelta(days=1)
            end = end + timedelta(days=1)
        blocks.append(
            {
                "what": item.what,
                "start": start.isoformat(),
                "end": end.isoformat(),
                "title": f"[적격] {posting.title[:28]} · {item.what}",
            }
        )
    plan.calendar_blocks = blocks[:2]
    return plan


def _priority_line(posting: Posting, decision: Decision, profile: Profile) -> str:
    goal = (profile.goals or [""])[0]
    if decision.status == Status.UNDETERMINED:
        return "판정에 필요한 값이 하나 남았다. 답을 받으면 바로 다시 판정한다."
    if "편입" in goal and posting.category == "transfer":
        return "편입 목표 기준 최우선. 필답 일정이 다른 준비를 앞선다."
    if "취업" in goal and posting.category == "contest":
        return "취업 목표 기준 우선. 포트폴리오에 바로 넣을 수 있는 산출물이 나온다."
    if posting.category == "housing":
        return "주거 목표 기준 검토 대상. 소득·세대주 요건을 먼저 확인한다."
    return "지원 가능. 마감 전 준비물만 확인하면 된다."


def render_brief(
    posting: Posting,
    decision: Decision,
    requirements: list[Requirement],
    profile: Profile,
    plan: ActionPlan,
    now: datetime,
) -> str:
    lines: list[str] = []
    lines.append(f"# {posting.title}")
    lines.append("")
    lines.append(
        f"- 판정: **{STATUS_LABEL[decision.status]}**  ·  마감 {_kst(posting.deadline) if posting.deadline else '미상'}"
        f"  ·  판정 시각 {_kst(decision.evaluated_at)}  ·  `{decision.decision_hash}`"
    )
    lines.append(f"- 요약: {_priority_line(posting, decision, profile)}")
    lines.append("")

    if decision.status == Status.UNDETERMINED:
        lines.append("## 확인이 필요한 한 가지")
        lines.append("")
        lines.append(f"> {decision.question}")
        lines.append("")
        lines.append("이 값이 들어오면 판정을 다시 계산한다. 그때까지는 지원 준비를 만들지 않는다.")
        lines.append("")

    ok_results = [
        r for r in decision.results
        if r.result.value == "true" and r.predicate not in {"deadline_after", "docs_required"}
    ]
    if ok_results:
        lines.append("## 충족한 요건")
        lines.append("")
        by_id = {r.requirement_id: r for r in requirements}
        for result in ok_results[:6]:
            req = by_id.get(result.requirement_id)
            quote = f'"{req.span.quote}"' if req and req.span else "(메타데이터)"
            lines.append(f"- {result.reason} — {quote}")
        lines.append("")

    if decision.failed:
        lines.append("## 미달")
        lines.append("")
        for item in decision.failed:
            lines.append(f"- {item.reason}" + (f' — "{item.quote}"' if item.quote else ""))
        lines.append("")

    if decision.unknown:
        lines.append("## 확인되지 않은 요건")
        lines.append("")
        for item in decision.unknown:
            lines.append(f"- {item.missing}" + (f' — "{item.quote}"' if item.quote else ""))
        lines.append("")

    if decision.warnings:
        lines.append("## 참고 경고")
        lines.append("")
        for warning in decision.warnings:
            lines.append(f"- {warning}")
        lines.append("")

    if plan.items:
        lines.append("## 준비물")
        lines.append("")
        lines.append("| 할 일 | 기한 | 예상 | 필수 |")
        lines.append("| --- | --- | --- | --- |")
        for item in plan.items:
            due = item.due.strftime("%m-%d") if item.due else "-"
            lines.append(
                f"| {item.what} | {due} | {item.effort_min}분 | {'예' if item.blocking else '아니오'} |"
            )
        lines.append("")

    if plan.calendar_blocks:
        lines.append("## 일정 초안 (승인 후 캘린더 반영)")
        lines.append("")
        for block in plan.calendar_blocks:
            lines.append(
                f"- {block['title']}: {_kst(datetime.fromisoformat(block['start']))} ~ "
                f"{datetime.fromisoformat(block['end']).astimezone(KST).strftime('%H:%M')}"
            )
        lines.append("")

    if decision.status == Status.ELIGIBLE:
        lines.append("## 승인 대기")
        lines.append("")
        lines.append("- 위 일정 초안을 캘린더에 넣을지, 지원서 제출을 진행할지 승인받은 뒤에 실행한다.")
        lines.append("")

    return "\n".join(lines)
