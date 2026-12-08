"""상태 기계와 개입 정책.

알림을 보낼지 말지는 이 파일 하나가 정한다. 판정이 바뀌지 않은 건, 이미 제출한 건,
자격 미달, 마감 경과는 알림을 만들지 않고 장부에만 남긴다. 침묵에도 이유를 붙여
나중에 "왜 조용했는지"를 답할 수 있게 한다.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .schema import Decision, LedgerEntry, Posting, State, Status

D3_DAYS = 3
REJECT_COOLDOWN_DAYS = 7


@dataclass(frozen=True)
class Transition:
    state: State
    notify: bool
    key: str | None
    reason: str
    kind: str  # eligible | undetermined | closing | revision | silent

    @property
    def silent(self) -> bool:
        return not self.notify


def stage_of(posting: Posting, now: datetime) -> str:
    if posting.deadline is None:
        return "open"
    if now > posting.deadline:
        return "closed"
    if (posting.deadline - now) <= timedelta(days=D3_DAYS):
        return "closing"
    return "open"


def suppression_key(posting_id: str, decision_hash: str, stage: str) -> str:
    return f"{posting_id}:{decision_hash}:{stage}"


def decide(
    entry: LedgerEntry,
    decision: Decision,
    posting: Posting,
    now: datetime,
    *,
    content_changed: bool = False,
    revision_note: str | None = None,
) -> Transition:
    """지금 이 공고에 대해 말을 걸어야 하는지 정한다."""
    stage = stage_of(posting, now)

    if stage == "closed":
        return Transition(State.EXPIRED, False, None, "마감이 지났다", "silent")
    if entry.submitted:
        return Transition(State.SUBMITTED, False, None, "이미 제출을 마친 건이다", "silent")
    if decision.status == Status.INELIGIBLE:
        return Transition(State.INELIGIBLE, False, None, "hard 요건 위반으로 자격 미달", "silent")
    if entry.rejected and entry.reject_until and entry.reject_until > now:
        return Transition(
            State.REJECTED, False, None,
            f"사용자가 거절한 건이라 {entry.reject_until:%m-%d}까지 재제안하지 않는다", "silent",
        )

    if content_changed:
        key = suppression_key(posting.posting_id, decision.decision_hash, f"revision:{posting.content_hash[:8]}")
        if key in entry.notified_keys:
            return Transition(State.ELIGIBLE, False, key, "같은 개정판은 이미 알렸다", "silent")
        return Transition(State.ELIGIBLE, True, key, revision_note or "공고가 정정되었다", "revision")

    if decision.status == Status.UNDETERMINED:
        key = suppression_key(posting.posting_id, decision.decision_hash, stage)
        if key in entry.notified_keys:
            return Transition(State.UNDETERMINED, False, key, "같은 조건으로 이미 질문했다", "silent")
        return Transition(State.UNDETERMINED, True, key, "판정에 필요한 값이 프로필에 없다", "undetermined")

    # eligible
    key = suppression_key(posting.posting_id, decision.decision_hash, stage)
    if stage == "closing":
        if key in entry.notified_keys:
            return Transition(State.ELIGIBLE, False, key, "마감 임박 알림을 이미 보냈다", "silent")
        return Transition(State.ELIGIBLE, True, key, "마감이 3일 이내로 들어왔다", "closing")

    if key in entry.notified_keys:
        return Transition(State.ELIGIBLE, False, key, "판정이 바뀌지 않았다", "silent")
    return Transition(State.ELIGIBLE, True, key, "새로 자격을 통과했다", "eligible")


def apply(entry: LedgerEntry, transition: Transition, decision: Decision, now: datetime) -> LedgerEntry:
    """전이를 장부에 반영한다. 알림을 보낸 경우에만 억제 키를 기록한다."""
    previous = entry.state
    entry.state = transition.state
    entry.decision_hash = decision.decision_hash
    entry.status = decision.status
    if transition.notify and transition.key and transition.key not in entry.notified_keys:
        entry.notified_keys.append(transition.key)
    entry.add_history(
        "transition",
        now,
        **{
            "from": previous.value,
            "to": transition.state.value,
            "notify": transition.notify,
            "kind": transition.kind,
            "reason": transition.reason,
            "decision_hash": decision.decision_hash,
        },
    )
    return entry


def reject(entry: LedgerEntry, now: datetime, reason: str) -> LedgerEntry:
    """사용자가 제안을 거절했을 때. 재제안 금지와 쿨다운을 기록한다."""
    entry.rejected = True
    entry.state = State.REJECTED
    entry.reject_until = now + timedelta(days=REJECT_COOLDOWN_DAYS)
    entry.add_history("rejected_by_user", now, reason=reason, cooldown_until=entry.reject_until.isoformat())
    return entry


def mark_submitted(entry: LedgerEntry, now: datetime, note: str = "") -> LedgerEntry:
    entry.submitted = True
    entry.state = State.SUBMITTED
    entry.add_history("submitted", now, note=note)
    return entry
