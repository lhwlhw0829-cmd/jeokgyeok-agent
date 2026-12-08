"""지원 장부.

공고별 상태, 판정 이력, 알림 억제 키, 거절·쿨다운을 한 파일에 모은다.
에이전트가 쓰고, 판정기가 읽는다. 외부로 나가지 않는 유일한 상태 저장소다.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .schema import LedgerEntry


class Ledger:
    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else None
        self.entries: dict[str, LedgerEntry] = {}
        if self.path and self.path.exists():
            self.load()

    # ------------------------------------------------------------------
    def load(self) -> None:
        assert self.path is not None
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self.entries = {
            pid: LedgerEntry.model_validate(row) for pid, row in payload.get("entries", {}).items()
        }

    def save(self) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "saved_at": datetime.now(timezone.utc).isoformat(),
            "entries": {pid: entry.model_dump(mode="json") for pid, entry in self.entries.items()},
        }
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # ------------------------------------------------------------------
    def get(self, posting_id: str) -> LedgerEntry:
        entry = self.entries.get(posting_id)
        if entry is None:
            entry = LedgerEntry(posting_id=posting_id)
            self.entries[posting_id] = entry
        return entry

    def mark_notified(self, posting_id: str, key: str) -> None:
        entry = self.get(posting_id)
        if key not in entry.notified_keys:
            entry.notified_keys.append(key)

    def summary(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for entry in self.entries.values():
            counts[entry.state.value] = counts.get(entry.state.value, 0) + 1
        return counts
