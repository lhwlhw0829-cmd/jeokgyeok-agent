"""Deep Agents 구성.

판정이 바뀐 공고만 이 에이전트의 입력이 된다. 에이전트는 원문과 인용을 읽고,
판정기를 도구로 다시 돌려 확인한 뒤, 브리프와 일정 초안을 만든다. 외부 행동
(캘린더 등록, 지원서 제출, 메일 발송)은 interrupt_on으로 막아 두고 승인 뒤에만 실행한다.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from langchain_core.callbacks import get_usage_metadata_callback
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from .callbacks import AuditCallback
from .llm import build_chat_model
from .runtime import RunContext
from .tools import make_tools

SYSTEM_PROMPT = """\
너는 "적격"이다. 한 사람의 자격·일정·선호를 구조화된 제약으로 유지하고, 새 공고가 들어오면
지원 가능 여부를 먼저 판정한 뒤 가능한 건만 준비를 만드는 개인 에이전트다.

지켜야 할 네 가지 원칙:
1. 증거 우선. 모든 문장과 판정에는 원문 인용이 붙는다. read_posting과 read_span으로 원문을
   확인하지 않은 요건은 말하지 않는다.
2. 판정 우선. 자격 판정은 check_eligibility 도구가 한다. 너는 그 결과를 바꾸거나 추측으로
   덮지 않는다. 판정이 ineligible이면 준비물을 만들지 않는다.
3. 침묵 기본. list_notifications에 없는 공고는 언급하지 않는다. 이미 제출한 건, 자격 미달,
   마감 경과, 판정이 바뀌지 않은 건은 조용히 넘긴다. 왜 조용했는지는 한 줄로만 적는다.
4. 행동 분리. draft_brief·list_action_plan 같은 읽기·작성 도구는 자유롭게 쓴다.
   propose_calendar_block, submit_application, send_email은 사람의 승인 없이는 실행되지
   않는다. 승인이 거절되면 같은 제안을 다시 만들지 않는다.

작업 순서:
- 알림 대상 공고마다 read_posting → (필요하면 read_span) → check_eligibility → draft_brief.
- 판정이 eligible이면 propose_calendar_block으로 일정 초안 중 첫 번째를 제안한다.
- 판정이 undetermined이면 브리프를 만들지 않고, 판정에 필요한 값 하나만 질문으로 정리한다.
- 마지막에 한국어로 3~6줄 요약을 쓴다. 무엇을 판정했고, 무엇을 제안했고, 무엇이 승인 대기인지.

문체는 담백한 보고서체로 쓴다. 감탄사, 이모지, 과장된 표현을 쓰지 않는다.
"""

COLLECTOR_PROMPT = """\
공고 수집·정규화 담당. read_posting으로 원문을 읽고, 제목·마감·지역·분류와 원문 길이를
정리해 보고한다. 판정하지 않는다."""

VERIFIER_PROMPT = """\
검증 담당. read_span과 check_eligibility로 요건 인용과 판정을 확인한다. 인용이 원문과
어긋나거나 판정과 요건이 맞지 않으면 그 사실을 보고한다. 판정을 바꾸지 않는다."""

DRAFTER_PROMPT = """\
작성 담당. draft_brief와 list_action_plan으로 준비물과 일정 초안을 정리한다. 승인 게이트가
걸린 도구는 직접 호출하지 않는다."""

SCRIBE_PROMPT = """\
기록 담당. 이번 실행에서 판정이 어떻게 바뀌었고 무엇이 승인 대기인지 장부 형태로 정리한다."""


@dataclass
class AgentRun:
    run_id: str
    thread_id: str
    resumed: bool = False
    interrupts: list[dict[str, Any]] = field(default_factory=list)
    pending: Any = None
    summary: dict[str, Any] = field(default_factory=dict)
    final_text: str = ""


@dataclass
class ApprovalPolicy:
    """이벤트에 적힌 사용자 결정. 데모에서 사람의 승인·거절을 대신한다."""

    submit: str = "pending"  # approve | reject | pending
    calendar: str = "approve"
    email: str = "approve"

    def decisions_for(self, action_requests: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for request in action_requests:
            name = request.get("name") or request.get("action") or ""
            if name == "submit_application":
                choice = self.submit
            elif name == "send_email":
                choice = self.email
            else:
                choice = self.calendar
            if choice == "pending":
                choice = "reject"
            entry: dict[str, Any] = {"type": choice}
            if choice == "reject":
                entry["message"] = "이번 실행에서는 진행하지 않는다."
            out.append(entry)
        return out


def build_agent(ctx: RunContext, checkpointer: Any | None = None, model: Any | None = None):
    tools = make_tools(ctx)
    return create_deep_agent_safe(
        tools=tools,
        checkpointer=checkpointer,
        model=model,
    )


def create_deep_agent_safe(tools, checkpointer=None, model=None):
    from deepagents import create_deep_agent

    return create_deep_agent(
        model=model or build_chat_model("agent"),
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        subagents=[
            {
                "name": "collector",
                "description": "공고 원문을 읽고 메타데이터를 정리한다",
                "system_prompt": COLLECTOR_PROMPT,
                "tools": [t for t in tools if getattr(t, "name", "") in {"read_posting", "list_notifications"}],
            },
            {
                "name": "verifier",
                "description": "요건 인용과 판정을 대조해 확인한다",
                "system_prompt": VERIFIER_PROMPT,
                "tools": [t for t in tools if getattr(t, "name", "") in {"read_span", "check_eligibility", "read_posting"}],
            },
            {
                "name": "drafter",
                "description": "결정 브리프와 준비물·일정 초안을 작성한다",
                "system_prompt": DRAFTER_PROMPT,
                "tools": [t for t in tools if getattr(t, "name", "") in {"draft_brief", "list_action_plan"}],
            },
            {
                "name": "scribe",
                "description": "이번 실행의 판정 변화와 승인 대기 항목을 장부 형태로 정리한다",
                "system_prompt": SCRIBE_PROMPT,
                "tools": [t for t in tools if getattr(t, "name", "") in {"list_notifications", "check_eligibility"}],
            },
        ],
        interrupt_on={
            "submit_application": {"allowed_decisions": ["approve", "reject"]},
            "send_email": {"allowed_decisions": ["approve", "edit", "reject"]},
            "propose_calendar_block": {"allowed_decisions": ["approve", "edit", "reject"]},
        },
        checkpointer=checkpointer or InMemorySaver(),
        name="jeokgyeok",
    )


def _record_rejections(ctx: RunContext, requests: list[dict[str, Any]], decisions: list[dict[str, Any]]) -> None:
    """사용자 거절을 장부에 남긴다. 지원서 거절은 7일 쿨다운, 일정 거절은 그 블록만 금지."""
    from .policy import reject as record_reject

    for request, decision in zip(requests, decisions):
        if decision.get("type") != "reject":
            continue
        name = request.get("name") or request.get("action")
        args = request.get("args") or {}
        posting_id = args.get("posting_id")
        if not posting_id:
            continue
        entry = ctx.ledger.get(posting_id)
        if name == "submit_application":
            record_reject(entry, ctx.now, decision.get("message", "사용자 거절"))
        elif name == "propose_calendar_block":
            index = int(args.get("block_index", 0))
            if index not in entry.rejected_blocks:
                entry.rejected_blocks.append(index)
            entry.add_history("calendar_rejected", ctx.now, block_index=index)
        else:
            entry.add_history("proposal_rejected", ctx.now, tool=name)
        ctx.ledger.save()


def _tokens(usage: Any) -> dict[str, Any]:
    """모델 호출 전체(서브에이전트 포함)의 토큰 사용량."""
    from .llm import estimate_cost, model_name

    meta = getattr(usage, "usage_metadata", None) or {}
    input_tokens = output_tokens = 0
    if isinstance(meta, dict):
        rows = meta.values() if all(isinstance(v, dict) for v in meta.values()) and "input_tokens" not in meta else [meta]
        for row in rows:
            input_tokens += int(row.get("input_tokens", 0) or 0)
            output_tokens += int(row.get("output_tokens", 0) or 0)
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "usd": estimate_cost(model_name("agent"), input_tokens, output_tokens),
    }


def _interrupt_value(result: dict[str, Any]) -> Any:
    return result.get("__interrupt__")


def run_agent(
    ctx: RunContext,
    message: str,
    *,
    policy: ApprovalPolicy | None = None,
    checkpointer: Any | None = None,
    thread_id: str | None = None,
    stop_at_approval: bool = False,
) -> AgentRun:
    """알림 1건에 대한 에이전트 실행. 승인 게이트에서 멈추면 resume으로 이어간다."""
    policy = policy or ApprovalPolicy()
    thread_id = thread_id or f"{ctx.run_id}-{abs(hash(message)) % 10**8}"
    agent = build_agent(ctx, checkpointer=checkpointer)
    callback = AuditCallback(ctx)
    config = {"configurable": {"thread_id": thread_id}, "callbacks": [callback]}

    usage_cm = get_usage_metadata_callback()
    usage = usage_cm.__enter__()
    result = agent.invoke({"messages": [HumanMessage(content=message)]}, config)
    pending = _interrupt_value(result)
    approvals: list[dict[str, Any]] = []
    resumed = False

    while pending:
        requests = []
        for interrupt in pending if isinstance(pending, (list, tuple)) else [pending]:
            value = getattr(interrupt, "value", interrupt)
            if isinstance(value, dict):
                requests.extend(value.get("action_requests", []) or [value])
        for request in requests:
            approvals.append(
                {
                    "tool": request.get("name") or request.get("action"),
                    "args": request.get("args"),
                }
            )
        if stop_at_approval:
            break
        decision_payload = {"decisions": policy.decisions_for(requests)}
        ctx.audit.write("approval", requests=requests, decisions=decision_payload["decisions"])
        _record_rejections(ctx, requests, decision_payload["decisions"])
        result = agent.invoke(Command(resume=decision_payload), config)
        pending = _interrupt_value(result)
        resumed = True

    final_text = ""
    messages = result.get("messages", []) if isinstance(result, dict) else []
    for msg in reversed(messages):
        if getattr(msg, "type", "") == "ai" and isinstance(getattr(msg, "content", ""), str) and msg.content.strip():
            final_text = msg.content.strip()
            break

    usage_cm.__exit__(None, None, None)
    tokens = _tokens(usage)
    run = AgentRun(
        run_id=ctx.run_id,
        thread_id=thread_id,
        resumed=resumed,
        interrupts=approvals,
        pending=pending,
        summary={**callback.summary(), **tokens},
        final_text=final_text,
    )
    ctx.write_json(f"agent/{thread_id}.json", {
        "thread_id": thread_id,
        "message": message,
        "final_text": final_text,
        "interrupts": approvals,
        "usage": run.summary,
        "pending": bool(pending),
    })
    return run


def resume_agent(
    ctx: RunContext,
    thread_id: str,
    decisions: list[dict[str, Any]],
    *,
    checkpointer: Any | None = None,
) -> AgentRun:
    """승인 대기 상태를 이어서 실행한다. 별도 프로세스에서 호출해도 된다."""
    agent = build_agent(ctx, checkpointer=checkpointer)
    callback = AuditCallback(ctx)
    config = {"configurable": {"thread_id": thread_id}, "callbacks": [callback]}
    from langgraph.types import Command as Cmd

    usage_cm = get_usage_metadata_callback()
    usage = usage_cm.__enter__()
    result = agent.invoke(Cmd(resume={"decisions": decisions}), config)
    usage_cm.__exit__(None, None, None)
    tokens = _tokens(usage)
    pending = _interrupt_value(result)
    final_text = ""
    for msg in reversed(result.get("messages", []) if isinstance(result, dict) else []):
        if getattr(msg, "type", "") == "ai" and isinstance(getattr(msg, "content", ""), str) and msg.content.strip():
            final_text = msg.content.strip()
            break
    return AgentRun(
        run_id=ctx.run_id,
        thread_id=thread_id,
        resumed=True,
        pending=pending,
        summary={**callback.summary(), **tokens},
        final_text=final_text,
    )
