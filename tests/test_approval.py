"""승인·거절 처리 테스트.

HITL 게이트는 LLM 없이도 검증할 수 있다. 거절이 장부에 남는지, 같은 제안이 다시
나오지 않는지를 확인한다.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from jeokgyeok.agent import ApprovalPolicy, _record_rejections
from jeokgyeok.ledger import Ledger
from jeokgyeok.runtime import RunContext
from jeokgyeok.schema import Posting, Profile, State
from jeokgyeok.tools import make_tools

NOW = datetime.fromisoformat("2026-12-08T09:30:00+09:00")


def _ctx(tmp_path: Path) -> RunContext:
    posting = Posting(posting_id="P1", title="t", retrieved_at=NOW, text="본문", deadline=NOW)
    return RunContext.create(
        now=NOW,
        postings={"P1": posting},
        requirements={},
        profile=Profile(user_id="u"),
        ledger=Ledger(tmp_path / "ledger.json"),
        commute={},
        workdir=tmp_path,
        run_id="t-approval",
    )


def test_policy_defaults_to_reject_when_pending():
    policy = ApprovalPolicy(submit="pending")
    decisions = policy.decisions_for([{"name": "submit_application", "args": {}}])
    assert decisions[0]["type"] == "reject"


def test_rejection_of_submission_sets_cooldown(tmp_path):
    ctx = _ctx(tmp_path)
    requests = [{"name": "submit_application", "args": {"posting_id": "P1"}}]
    decisions = [{"type": "reject", "message": "이번에는 넘긴다"}]
    _record_rejections(ctx, requests, decisions)
    entry = ctx.ledger.get("P1")
    assert entry.rejected is True
    assert entry.state == State.REJECTED
    assert entry.reject_until is not None and entry.reject_until > NOW
    assert entry.history[-1]["event"] == "rejected_by_user"


def test_rejected_calendar_block_is_not_proposed_again(tmp_path):
    ctx = _ctx(tmp_path)
    requests = [{"name": "propose_calendar_block", "args": {"posting_id": "P1", "block_index": 0}}]
    decisions = [{"type": "reject"}]
    _record_rejections(ctx, requests, decisions)
    assert ctx.ledger.get("P1").rejected_blocks == [0]
