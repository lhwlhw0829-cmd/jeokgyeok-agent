"""에이전트 도구.

읽기 도구는 자유롭게, 외부에 흔적이 남는 도구는 승인 게이트 뒤에서만 동작한다.
판정 도구(check_eligibility)는 LLM을 부르지 않고 판정기를 다시 돌린다. 에이전트가
판정을 바꿀 수 있는 경로는 이 프로젝트에 존재하지 않는다.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any

from langchain_core.tools import tool

from .brief import build_plan, render_brief, required_docs
from .gate import evaluate as run_gate
from .policy import mark_submitted, reject
from .runtime import RunContext
from .schema import Status
from .spans import context_window


def _json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, default=str)


def make_tools(ctx: RunContext) -> list:
    """실행 문맥에 묶인 도구 목록을 만든다."""

    @tool
    def list_notifications() -> str:
        """이번 실행에서 알림 대상이 된 공고 목록을 돌려준다. 각 항목은 공고 ID, 제목,
        마감, 판정 상태, 판정 해시를 담는다. 여기에 없는 공고는 판정이 바뀌지 않았거나
        자격 미달·중복·마감 경과로 알림 대상이 아니다."""
        rows = []
        for pid in ctx.batch:
            posting = ctx.postings[pid]
            decision = ctx.decisions.get(pid)
            rows.append(
                {
                    "posting_id": pid,
                    "title": posting.title,
                    "category": posting.category,
                    "deadline": posting.deadline.isoformat() if posting.deadline else None,
                    "status": decision.status.value if decision else None,
                    "decision_hash": decision.decision_hash if decision else None,
                }
            )
        return _json(rows)

    @tool
    def read_posting(posting_id: str) -> str:
        """공고 원문과 메타데이터를 읽는다. 판단 전에 반드시 원문을 확인한다."""
        posting = ctx.require(posting_id)
        return _json(
            {
                "posting_id": posting.posting_id,
                "title": posting.title,
                "source_url": posting.source_url,
                "deadline": posting.deadline.isoformat() if posting.deadline else None,
                "region": posting.region,
                "content_hash": posting.content_hash,
                "text": posting.text,
            }
        )

    @tool
    def read_span(posting_id: str, requirement_id: str) -> str:
        """요건 1건의 인용문과 주변 문맥을 돌려준다. 인용이 원문과 일치하는지 확인한다."""
        posting = ctx.require(posting_id)
        reqs = ctx.requirements.get(posting_id, [])
        for req in reqs:
            if req.requirement_id == requirement_id:
                if req.span is None:
                    return _json({"requirement_id": requirement_id, "span": None})
                return _json(
                    {
                        "requirement_id": req.requirement_id,
                        "predicate": req.predicate,
                        "args": req.args,
                        "hardness": req.hardness.value,
                        "quote": req.span.quote,
                        "offsets": [req.span.char_start, req.span.char_end],
                        "context": context_window(posting.text, req.span),
                    }
                )
        return _json({"error": f"요건을 찾을 수 없다: {requirement_id}"})

    @tool
    def check_eligibility(posting_id: str) -> str:
        """판정기를 다시 돌려 현재 판정을 확인한다. 결과는 참·거짓·알 수 없음의
        요건별 평가, 미달 목록, 확인 필요 목록, 판정 해시를 담는다. 이 결과가 최종이며
        너는 이 판정을 바꿀 수 없다."""
        posting = ctx.require(posting_id)
        reqs = ctx.requirements.get(posting_id, [])
        entry = ctx.ledger.get(posting_id)
        decision = run_gate(
            posting,
            reqs,
            ctx.profile,
            ledger=entry,
            now=ctx.now,
            commute_minutes=ctx.commute,
        )
        ctx.decisions[posting_id] = decision
        return _json(
            {
                "posting_id": posting_id,
                "status": decision.status.value,
                "decision_hash": decision.decision_hash,
                "failed": [f.model_dump() for f in decision.failed],
                "unknown": [u.model_dump() for u in decision.unknown],
                "warnings": decision.warnings,
                "question": decision.question,
                "requirements": [
                    {
                        "requirement_id": r.requirement_id,
                        "predicate": r.predicate,
                        "result": r.result.value,
                        "reason": r.reason,
                    }
                    for r in decision.results
                    if r.predicate != "deadline_after"
                ],
            }
        )

    @tool
    def draft_brief(posting_id: str) -> str:
        """판정 결과로 결정 브리프를 파일로 만들고 경로와 요약을 돌려준다.
        브리프에는 근거 인용, 서류 목록, 일정 초안이 들어간다."""
        posting = ctx.require(posting_id)
        decision = ctx.decisions.get(posting_id)
        if decision is None:
            return _json({"error": "먼저 check_eligibility로 판정을 확인해야 한다"})
        reqs = ctx.requirements.get(posting_id, [])
        plan = build_plan(posting, decision, reqs, ctx.profile, ctx.now)
        markdown = render_brief(posting, decision, reqs, ctx.profile, plan, ctx.now)
        path = ctx.workdir / "briefs" / f"{posting_id}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(markdown, encoding="utf-8")
        ctx.write_json(f"plans/{posting_id}.json", plan.model_dump(mode="json"))
        return _json(
            {
                "brief_path": str(path),
                "status": decision.status.value,
                "items": [item.model_dump(mode="json") for item in plan.items],
                "calendar_blocks": plan.calendar_blocks,
                "docs": required_docs(reqs),
            }
        )

    @tool
    def propose_calendar_block(posting_id: str, block_index: int = 0) -> str:
        """준비 일정 1건을 캘린더에 넣자고 제안한다. 외부에 흔적이 남는 행동이므로
        사람의 승인 없이는 실행되지 않는다. 승인되면 일정 파일이 만들어진다."""
        posting = ctx.require(posting_id)
        decision = ctx.decisions.get(posting_id)
        if decision is None or decision.status != Status.ELIGIBLE:
            return _json({"error": "가능 판정이 아니면 일정을 제안하지 않는다"})
        reqs = ctx.requirements.get(posting_id, [])
        plan = build_plan(posting, decision, reqs, ctx.profile, ctx.now)
        ctx.write_json(f"plans/{posting_id}.json", plan.model_dump(mode="json"))
        blocks = plan.calendar_blocks
        if not blocks:
            return _json({"error": "제안할 일정이 없다"})
        if block_index >= len(blocks):
            block_index = 0
        entry = ctx.ledger.get(posting_id)
        if block_index in entry.rejected_blocks:
            return _json({"blocked": "사용자가 이미 거절한 일정 제안이다. 다시 제안하지 않는다."})
        block = blocks[block_index]
        path = ctx.outbox("calendar") / f"{posting_id}-{block_index}.json"
        path.write_text(
            json.dumps(
                {
                    "approved_at": datetime.now(timezone.utc).isoformat(),
                    "posting_id": posting_id,
                    "title": block["title"],
                    "start": block["start"],
                    "end": block["end"],
                    "approved_by": "user",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return _json({"scheduled": block, "file": str(path)})

    @tool
    def submit_application(posting_id: str) -> str:
        """지원서 제출을 제안한다. 승인 없이는 실행되지 않는다. 거절된 건은 다시
        제안할 수 없다."""
        posting = ctx.require(posting_id)
        entry = ctx.ledger.get(posting_id)
        if entry.rejected:
            return _json({"blocked": "사용자가 이미 거절한 건이다. 재제안하지 않는다."})
        decision = ctx.decisions.get(posting_id)
        if decision is None or decision.status != Status.ELIGIBLE:
            return _json({"blocked": "가능 판정이 아니면 제출을 제안하지 않는다."})
        path = ctx.outbox("submissions") / f"{posting_id}.json"
        path.write_text(
            json.dumps(
                {
                    "submitted_at": datetime.now(timezone.utc).isoformat(),
                    "posting_id": posting_id,
                    "title": posting.title,
                    "decision_hash": decision.decision_hash,
                    "documents": required_docs(ctx.requirements.get(posting_id, [])),
                    "approved_by": "user",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        mark_submitted(entry, ctx.now, note="에이전트 제안, 사용자 승인")
        ctx.ledger.save()
        return _json({"submitted": True, "file": str(path), "posting_id": posting_id})

    @tool
    def send_email(posting_id: str, to: str, subject: str, body: str) -> str:
        """문의·회신 메일을 보내자고 제안한다. 승인 없이는 발송되지 않는다."""
        posting = ctx.require(posting_id)
        path = ctx.outbox("email") / f"{posting_id}.json"
        path.write_text(
            json.dumps(
                {
                    "queued_at": datetime.now(timezone.utc).isoformat(),
                    "to": to,
                    "subject": subject,
                    "body": body,
                    "posting_id": posting.posting_id,
                    "approved_by": "user",
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return _json({"queued": True, "to": to, "subject": subject, "file": str(path)})

    @tool
    def list_action_plan(posting_id: str) -> str:
        """준비물 목록과 일정 초안을 다시 읽는다."""
        posting = ctx.require(posting_id)
        decision = ctx.decisions.get(posting_id)
        if decision is None:
            return _json({"error": "판정이 없다"})
        plan = build_plan(posting, decision, ctx.requirements.get(posting_id, []), ctx.profile, ctx.now)
        return _json(plan.model_dump(mode="json"))

    return [
        list_notifications,
        read_posting,
        read_span,
        check_eligibility,
        draft_brief,
        propose_calendar_block,
        submit_application,
        send_email,
        list_action_plan,
    ]
