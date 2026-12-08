"""공고 수집·정규화.

수집 단계에서 하는 일은 세 가지다. 원문을 고정하고(스냅샷), 내용 해시를 남기고,
이전 스냅샷과의 차이를 계산한다. 정정 공고 알림은 이 차이에서 나온다.
"""

from __future__ import annotations

import difflib
import hashlib
import json
from datetime import datetime
from pathlib import Path

from .schema import Posting, Profile

ROOT = Path(__file__).resolve().parents[2]


def load_posting(path: str | Path) -> Posting:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return Posting.model_validate(data)


def load_postings(directory: str | Path) -> list[Posting]:
    base = Path(directory)
    out = [load_posting(p) for p in sorted(base.glob("*.json"))]
    return out


def load_profile(path: str | Path) -> Profile:
    return Profile.model_validate(json.loads(Path(path).read_text(encoding="utf-8")))


def snapshot(posting: Posting, directory: str | Path) -> Path:
    """수집 시점 원문을 고정한다. 같은 해시면 다시 쓰지 않는다."""
    base = Path(directory)
    base.mkdir(parents=True, exist_ok=True)
    target = base / f"{posting.posting_id}-{posting.content_hash[:12]}.txt"
    if not target.exists():
        target.write_text(posting.text, encoding="utf-8")
    return target


def _sentences(text: str) -> list[str]:
    out: list[str] = []
    buf = ""
    for ch in text:
        buf += ch
        if ch in ".!?。\n" or (ch == "다" and buf.endswith("다.")):
            out.append(buf.strip())
            buf = ""
    if buf.strip():
        out.append(buf.strip())
    return [s for s in out if s]


def diff_postings(old: Posting, new: Posting) -> dict:
    """개정 전후를 비교한다. 알림에는 이 결과의 요약만 싣는다."""
    changes: dict = {"posting_id": new.posting_id, "content_changed": old.content_hash != new.content_hash}
    fields = {}
    for name in ("title", "deadline", "region", "host"):
        a, b = getattr(old, name), getattr(new, name)
        if a != b:
            fields[name] = {"from": str(a), "to": str(b)}
    changes["fields"] = fields

    added: list[str] = []
    removed: list[str] = []
    for line in difflib.unified_diff(_sentences(old.text), _sentences(new.text), lineterm="", n=0):
        if line.startswith("+") and not line.startswith("+++"):
            added.append(line[1:].strip())
        elif line.startswith("-") and not line.startswith("---"):
            removed.append(line[1:].strip())
    changes["added"] = [s for s in added if s]
    changes["removed"] = [s for s in removed if s]
    changes["changed"] = bool(fields or changes["added"] or changes["removed"])
    return changes


def content_hash_of(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
