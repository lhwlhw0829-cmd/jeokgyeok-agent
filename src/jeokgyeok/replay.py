"""이벤트 재생.

실시간 연동 대신 로컬 이벤트 스트림을 재생한다. 공고 도착, 공고 정정, 사용자 답변을
같은 경로로 흘려보내므로 데모와 평가가 같은 코드를 쓴다.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .agent import AgentRun, ApprovalPolicy, resume_agent, run_agent
from .extract import extract_requirements
from .gate import evaluate
from .normalize import diff_postings, load_posting, load_profile
from .policy import apply as apply_transition
from .policy import decide
from .runtime import RunContext
from .schema import Constraint, Decision, LedgerEntry, Posting, Profile


@dataclass
class EventResult:
    event_id: str
    at: str
    kind: str
    posting_id: str
    status: str | None = None
    notified: bool = False
    transition: str = ""
    reason: str = ""
    decision_hash: str | None = None
    question: str | None = None
    agent: dict[str, Any] | None = None
    diff: dict[str, Any] | None = None
    files: list[str] = field(default_factory=list)


def _load_events(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def _agent_message(event: dict[str, Any], posting: Posting, decision: Decision) -> str:
    base = (
        f"[{event['event_id']}] {event.get('note', '')}\n"
        f"공고: {posting.posting_id} · {posting.title}\n"
        f"마감: {posting.deadline.isoformat() if posting.deadline else '미상'}\n"
        f"현재 판정: {decision.status.value} (hash {decision.decision_hash})\n"
    )
    if decision.status.value == "undetermined":
        return base + (
            "이 건은 판정 보류다. 원문 인용과 요건을 확인하고, 판정을 바꾸려면 필요한 값 하나를 "
            "질문으로 정리해라. 브리프나 일정은 만들지 않는다."
        )
    tail = (
        "이 건에 대해 원문을 확인하고 판정을 재확인한 뒤, 결정 브리프와 준비물·일정 초안을 만들고 "
        "일정 초안 첫 번째를 캘린더에 넣자고 제안해라. 승인 없이는 실행되지 않는다는 것을 기억한다."
    )
    if event.get("approval"):
        tail += " 이 건은 지원서 제출 제안까지 진행해 승인 절차를 거친다."
    return base + tail


def process_event(
    event: dict[str, Any],
    ctx: RunContext,
    *,
    data_dir: Path,
    run_agents: bool = True,
    checkpointer: Any | None = None,
    stop_at_approval: bool = False,
    profile_path: Path | None = None,
) -> tuple[EventResult, AgentRun | None]:
    kind = event["kind"]
    posting_id = event["posting_id"]
    at = datetime.fromisoformat(event["at"])
    ctx.now = at

    diff = None
    content_changed = False
    if kind == "posting_revised":
        old = ctx.postings.get(posting_id)
        revision_path = Path(event.get("revision") or f"data/revisions/{posting_id}.json")
        if not revision_path.is_absolute():
            revision_path = data_dir.parent / revision_path
        new = load_posting(revision_path)
        if old is not None:
            diff = diff_postings(old, new)
            content_changed = diff["changed"]
        ctx.postings[posting_id] = new

    if kind == "user_answer":
        key = event["constraint_key"]
        value = event["value"]
        constraints = [c for c in ctx.profile.constraints if c.key != key]
        constraints.append(Constraint(key=key, value=value, source="사용자 답변", confidence=1.0))
        ctx.profile = ctx.profile.model_copy(update={"constraints": constraints})
        ctx.audit.write("profile_update", key=key, value=value, profile_version=ctx.profile.version)

    posting = ctx.postings[posting_id]
    entry = ctx.ledger.get(posting_id)

    if posting.content_hash not in {p.content_hash for p in ctx.postings.values()}:
        pass  # 방어적 코드: 위에서 이미 갱신했다

    reqs, dropped, usage = extract_requirements(posting, data_dir / "extract")
    ctx.requirements[posting_id] = reqs

    decision = evaluate(
        posting,
        reqs,
        ctx.profile,
        ledger=entry,
        now=at,
        commute_minutes=ctx.commute,
    )
    ctx.decisions[posting_id] = decision

    revision_note = None
    if diff and diff.get("changed"):
        bits = []
        for name, change in (diff.get("fields") or {}).items():
            bits.append(f"{name} {change['from']} → {change['to']}")
        for line in diff.get("added", [])[:2]:
            bits.append(f"추가: {line}")
        revision_note = "공고 정정 · " + " ; ".join(bits) if bits else "공고 정정"

    transition = decide(
        entry,
        decision,
        posting,
        at,
        content_changed=content_changed,
        revision_note=revision_note,
    )
    apply_transition(entry, transition, decision, at)
    ctx.ledger.save()

    result = EventResult(
        event_id=event["event_id"],
        at=event["at"],
        kind=kind,
        posting_id=posting_id,
        status=decision.status.value,
        notified=transition.notify,
        transition=transition.kind,
        reason=transition.reason,
        decision_hash=decision.decision_hash,
        question=decision.question,
        diff=diff,
    )
    ctx.audit.write(
        "decision",
        event_id=event["event_id"],
        posting_id=posting_id,
        status=decision.status.value,
        decision_hash=decision.decision_hash,
        requirements=[
            {"predicate": r.predicate, "args": r.args, "span": r.span.model_dump() if r.span else None,
             "result": next((x.result.value for x in decision.results if x.requirement_id == r.requirement_id), None)}
            for r in reqs
        ],
        failed=[f.model_dump() for f in decision.failed],
        unknown=[u.model_dump() for u in decision.unknown],
        dropped=dropped,
        notify=transition.notify,
        notify_kind=transition.kind,
        silent_reason=None if transition.notify else transition.reason,
        extraction_usage=usage,
    )

    agent_run = None
    if transition.notify and run_agents:
        ctx.batch = [posting_id]
        policy = ApprovalPolicy(submit=event.get("approval", "pending"))
        agent_run = run_agent(
            ctx,
            _agent_message(event, posting, decision),
            policy=policy,
            checkpointer=checkpointer,
            stop_at_approval=stop_at_approval,
        )
        result.agent = {
            "thread_id": agent_run.thread_id,
            "final_text": agent_run.final_text,
            "interrupts": agent_run.interrupts,
            "usage": agent_run.summary,
            "pending": bool(agent_run.pending),
        }
        result.files = [str(p.relative_to(ctx.workdir)) for p in sorted(ctx.workdir.rglob("*")) if p.is_file()]
    return result, agent_run


def replay(
    *,
    data_dir: str | Path,
    profile_id: str,
    events_path: str | Path,
    run_root: str | Path,
    run_agents: bool = True,
    stop_at_approval: bool = False,
    checkpointer: Any | None = None,
    run_id: str | None = None,
    skip: int = 0,
    limit: int | None = None,
) -> dict[str, Any]:
    data_dir = Path(data_dir)
    events = _load_events(Path(events_path))
    events = events[skip : (skip + limit) if limit else None]
    postings = {p.posting_id: p for p in (load_posting(p) for p in sorted((data_dir / "postings").glob("*.json")))}
    profile = load_profile(data_dir / "profile" / f"{profile_id}.json")
    commute = json.loads((data_dir / "profile" / "commute.json").read_text(encoding="utf-8"))["minutes"]

    from .ledger import Ledger

    run_dir = Path(run_root)
    if run_id is None:
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]
    ledger_path = run_dir / run_id / "ledger.json"
    seed = data_dir / "ledger_initial.json"
    if seed.exists() and not ledger_path.exists():
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        ledger_path.write_text(seed.read_text(encoding="utf-8"), encoding="utf-8")
    ctx = RunContext.create(
        now=datetime.fromisoformat(events[0]["at"]) if events else datetime.now(timezone.utc),
        postings=postings,
        requirements={},
        profile=profile,
        ledger=Ledger(ledger_path),
        commute=commute,
        workdir=run_dir,
        run_id=run_id,
    )

    results: list[EventResult] = []
    pending_runs: list[tuple[str, AgentRun]] = []
    for event in events:
        result, agent_run = process_event(
            event,
            ctx,
            data_dir=data_dir,
            run_agents=run_agents,
            checkpointer=checkpointer,
            stop_at_approval=stop_at_approval,
        )
        results.append(result)
        if agent_run and agent_run.pending:
            pending_runs.append((event["event_id"], agent_run))

    summary = {
        "run_id": ctx.run_id,
        "profile": profile_id,
        "profile_version": profile.version,
        "events": len(results),
        "notified": sum(1 for r in results if r.notified),
        "silent": sum(1 for r in results if not r.notified),
        "silent_reasons": _count(r.reason for r in results if not r.notified),
        "statuses": _count(r.status for r in results),
        "pending_approvals": [
            {"event_id": eid, "thread_id": run.thread_id, "interrupts": run.interrupts}
            for eid, run in pending_runs
        ],
        "results": [r.__dict__ for r in results],
    }
    ctx.write_json("summary.json", summary)

    # 이벤트별 결과를 한 파일로 모아 둔다. 보고서와 데모가 이 파일을 읽는다.
    ctx.write_json(
        "events.jsonl.tmp",
        [r.__dict__ for r in results],
    )
    lines = [json.dumps(r.__dict__, ensure_ascii=False, default=str) for r in results]
    events_file = ctx.workdir / "events.jsonl"
    mode = "a" if skip else "w"
    with events_file.open(mode, encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    (ctx.workdir / f"summary-{results[0].event_id if results else 'empty'}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (ctx.workdir / "events.jsonl.tmp").unlink(missing_ok=True)
    return {"ctx": ctx, "summary": summary, "results": results}


def _count(values) -> dict[str, int]:
    out: dict[str, int] = {}
    for value in values:
        if value is None:
            continue
        out[str(value)] = out.get(str(value), 0) + 1
    return out
