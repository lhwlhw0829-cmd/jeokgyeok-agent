"""데이터 모델.

판정에 쓰이는 모든 값은 이 모듈의 타입을 통과한다. 파일에서 읽은 JSON이
그대로 판정기로 흘러가지 않도록, 필드 누락과 타입 오류는 여기서 걸러진다.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, timedelta, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

KST = timezone(timedelta(hours=9))


def canonical_json(value: Any) -> str:
    """해시 계산용 정규화 JSON. 키 순서와 공백에 흔들리지 않는다."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def short_hash(value: Any, length: int = 12) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()[:length]


class Tri(str, Enum):
    """3값 논리. 참·거짓·알 수 없음."""

    TRUE = "true"
    FALSE = "false"
    UNKNOWN = "unknown"


class Hardness(str, Enum):
    HARD = "hard"
    SOFT = "soft"


class Status(str, Enum):
    ELIGIBLE = "eligible"
    INELIGIBLE = "ineligible"
    UNDETERMINED = "undetermined"


class State(str, Enum):
    DISCOVERED = "discovered"
    ELIGIBLE = "eligible"
    INELIGIBLE = "ineligible"
    UNDETERMINED = "undetermined"
    PREPARED = "prepared"
    AWAITING_APPROVAL = "awaiting_approval"
    SUBMITTED = "submitted"
    REJECTED = "rejected"
    EXPIRED = "expired"
    DROPPED = "dropped"


class Span(BaseModel):
    """원문 인용 위치. quote가 원문에 그대로 존재할 때만 verified=True."""

    model_config = ConfigDict(frozen=True)

    doc_id: str
    char_start: int
    char_end: int
    quote: str
    verified: bool = True

    @property
    def span_id(self) -> str:
        return short_hash([self.doc_id, self.char_start, self.char_end, self.quote], 10)


class Constraint(BaseModel):
    """프로필 제약 1건. source는 이 값이 어디서 왔는지를 남긴다."""

    key: str
    value: Any
    unit: str | None = None
    source: str = ""
    confidence: float = 1.0


class ScheduleItem(BaseModel):
    id: str
    start: datetime
    end: datetime
    kind: Literal["class", "work", "exam", "personal"] = "work"
    fixed: bool = True


class Profile(BaseModel):
    """사용자 프로필. 판정의 입력이며, 에이전트가 스스로 고치지 않는다."""

    user_id: str
    label: str = ""
    goals: list[str] = Field(default_factory=list)
    preferences: list[str] = Field(default_factory=list)
    constraints: list[Constraint] = Field(default_factory=list)
    schedule: list[ScheduleItem] = Field(default_factory=list)

    def get(self, key: str, default: Any = None) -> Any:
        for c in self.constraints:
            if c.key == key:
                return c.value
        return default

    def has(self, key: str) -> bool:
        return any(c.key == key for c in self.constraints)

    def source_of(self, key: str) -> str:
        for c in self.constraints:
            if c.key == key:
                return c.source
        return ""

    @property
    def version(self) -> str:
        payload = [
            [c.key, c.value, c.unit] for c in sorted(self.constraints, key=lambda c: c.key)
        ]
        return short_hash({"constraints": payload, "goals": self.goals}, 16)


class Document(BaseModel):
    doc_id: str
    kind: Literal["html", "pdf", "text"] = "text"
    path: str | None = None
    sha256: str = ""


class Posting(BaseModel):
    """공고 1건. text는 정규화 이전 원문이며 스팬의 기준 좌표계다."""

    model_config = ConfigDict(validate_assignment=True)

    posting_id: str
    title: str
    source_url: str = ""
    retrieved_at: datetime
    category: Literal["transfer", "contest", "housing", "scholarship", "job"] = "contest"
    deadline: datetime | None = None
    region: str | None = None
    host: str | None = None
    text: str
    documents: list[Document] = Field(default_factory=list)
    content_hash: str = ""
    revision: int = 1

    @model_validator(mode="after")
    def _fill_hash(self) -> "Posting":
        if not self.content_hash:
            self.content_hash = hashlib.sha256(self.text.encode("utf-8")).hexdigest()
        if not self.documents:
            self.documents = [
                Document(
                    doc_id=f"{self.posting_id}-doc1",
                    kind="text",
                    sha256=self.content_hash,
                )
            ]
        return self

    @property
    def deadline_kst(self) -> datetime | None:
        return self.deadline.astimezone(KST) if self.deadline else None


class Requirement(BaseModel):
    """공고 원문에서 추출한 요건 1건. predicate는 술어 레지스트리의 이름이다."""

    requirement_id: str
    posting_id: str
    doc_id: str
    predicate: str
    args: dict[str, Any] = Field(default_factory=dict)
    hardness: Hardness = Hardness.HARD
    span: Span | None = None
    note: str = ""

    @property
    def hard(self) -> bool:
        return self.hardness == Hardness.HARD


class PredicateResult(BaseModel):
    requirement_id: str
    predicate: str
    hardness: Hardness
    result: Tri
    reason: str
    detail: dict[str, Any] = Field(default_factory=dict)


class FailedItem(BaseModel):
    requirement_id: str
    predicate: str
    reason: str
    quote: str | None = None


class UnknownItem(BaseModel):
    requirement_id: str
    predicate: str
    missing: str
    quote: str | None = None


class Decision(BaseModel):
    posting_id: str
    profile_id: str
    profile_version: str
    posting_hash: str
    evaluated_at: datetime
    status: Status
    results: list[PredicateResult] = Field(default_factory=list)
    failed: list[FailedItem] = Field(default_factory=list)
    unknown: list[UnknownItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    question: str | None = None
    decision_hash: str = ""

    def computed_hash(self) -> str:
        payload = {
            "posting": self.posting_id,
            "posting_hash": self.posting_hash,
            "profile": self.profile_id,
            "profile_version": self.profile_version,
            "results": sorted(
                [r.requirement_id, r.predicate, r.result.value] for r in self.results
            ),
        }
        return short_hash(payload, 16)

    def finalize(self) -> "Decision":
        self.decision_hash = self.computed_hash()
        return self


class ActionItem(BaseModel):
    what: str
    due: date | None = None
    effort_min: int = 0
    blocking: bool = False
    docs: list[str] = Field(default_factory=list)


class ActionPlan(BaseModel):
    posting_id: str
    items: list[ActionItem] = Field(default_factory=list)
    calendar_blocks: list[dict[str, Any]] = Field(default_factory=list)


class LedgerEntry(BaseModel):
    """장부 1행. 판정 이력과 알림 억제 상태를 함께 보관한다."""

    posting_id: str
    state: State = State.DISCOVERED
    decision_hash: str | None = None
    status: Status | None = None
    content_hash: str | None = None
    notified_keys: list[str] = Field(default_factory=list)
    reject_until: datetime | None = None
    rejected: bool = False
    rejected_blocks: list[int] = Field(default_factory=list)
    submitted: bool = False
    resolved: bool = False
    history: list[dict[str, Any]] = Field(default_factory=list)

    def add_history(self, event: str, at: datetime, **extra: Any) -> None:
        self.history.append({"at": at.isoformat(), "event": event, **extra})
