"""실행 문맥과 감사 로그.

한 번의 실행(run)이 읽고 쓰는 모든 상태를 한 객체에 담는다. 도구는 이 문맥만 보므로
실행끼리 상태가 섞이지 않는다. 감사 로그는 실행 단위 JSONL로 남겨 오프라인에서도
입력·근거·판정·도구 호출·보류 사유를 그대로 따라갈 수 있다.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .schema import Decision, Posting, Profile, Requirement


class AuditLog:
    def __init__(self, path: Path, run_id: str) -> None:
        self.path = path
        self.run_id = run_id
        path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, kind: str, **fields: Any) -> None:
        row = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "run_id": self.run_id,
            "kind": kind,
            **fields,
        }
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    def tool_call(self, name: str, args: dict[str, Any], result: Any, ms: int = 0) -> None:
        self.write("tool_call", tool=name, args=args, result=str(result)[:600], ms=ms)


@dataclass
class RunContext:
    run_id: str
    now: datetime
    postings: dict[str, Posting]
    requirements: dict[str, list[Requirement]]
    profile: Profile
    ledger: Any  # Ledger
    commute: dict[str, int]
    workdir: Path
    audit: AuditLog
    decisions: dict[str, Decision] = field(default_factory=dict)
    batch: list[str] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def create(
        cls,
        *,
        now: datetime,
        postings: dict[str, Posting],
        requirements: dict[str, list[Requirement]],
        profile: Profile,
        ledger: Any,
        commute: dict[str, int],
        workdir: Path,
        run_id: str | None = None,
    ) -> "RunContext":
        run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]
        workdir = Path(workdir) / run_id
        workdir.mkdir(parents=True, exist_ok=True)
        return cls(
            run_id=run_id,
            now=now,
            postings=postings,
            requirements=requirements,
            profile=profile,
            ledger=ledger,
            commute=commute,
            workdir=workdir,
            audit=AuditLog(workdir / "audit.jsonl", run_id),
        )

    # ------------------------------------------------------------------
    def outbox(self, action: str) -> Path:
        path = self.workdir / "outbox" / action
        path.mkdir(parents=True, exist_ok=True)
        return path

    def require(self, posting_id: str) -> Posting:
        if posting_id not in self.postings:
            raise KeyError(f"알 수 없는 공고: {posting_id}")
        return self.postings[posting_id]

    def decision_for(self, posting_id: str) -> Decision | None:
        return self.decisions.get(posting_id)

    def write_json(self, name: str, payload: Any) -> Path:
        path = self.workdir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        return path
