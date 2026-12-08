"""실행 기록 합치기.

이벤트를 여러 번에 나누어 재생했을 때(시간 제한) events.jsonl과 장부를 모아
최종 요약과 비용을 만든다. 실행 기록 5건 요약도 여기서 뽑는다.

실행: python scripts/merge_run.py runs/demo
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main(run_dir: str) -> None:
    base = Path(run_dir)
    events = [json.loads(line) for line in (base / "events.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    ledger = json.loads((base / "ledger.json").read_text(encoding="utf-8"))["entries"]

    usd = sum((e.get("agent") or {}).get("usage", {}).get("usd", 0) or 0 for e in events)
    tokens_in = sum((e.get("agent") or {}).get("usage", {}).get("input_tokens", 0) or 0 for e in events)
    tokens_out = sum((e.get("agent") or {}).get("usage", {}).get("output_tokens", 0) or 0 for e in events)
    notified = [e for e in events if e["notified"]]
    silent = [e for e in events if not e["notified"]]

    summary = {
        "run": base.name,
        "events": len(events),
        "notified": len(notified),
        "silent": len(silent),
        "silent_reasons": _count(e["reason"] for e in silent),
        "statuses": _count(e["status"] for e in events),
        "agent_runs": len(notified),
        "cost": {
            "usd": round(usd, 4),
            "input_tokens": tokens_in,
            "output_tokens": tokens_out,
            "usd_per_notification": round(usd / len(notified), 4) if notified else 0,
        },
        "ledger_states": _count(v["state"] for v in ledger.values()),
        "records": {
            "R1": _record(events, "E01"),
            "R2": _record(events, "E06"),
            "R3": _record(events, "E07"),
            "R4": _record(events, "E04"),
            "R5": _record(events, "E11"),
        },
    }
    (base / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "records"}, ensure_ascii=False, indent=2))


def _record(events: list[dict], event_id: str) -> dict:
    for event in events:
        if event["event_id"] == event_id:
            agent = event.get("agent") or {}
            return {
                "event_id": event_id,
                "posting_id": event["posting_id"],
                "status": event["status"],
                "notified": event["notified"],
                "kind": event["transition"],
                "reason": event["reason"],
                "decision_hash": event["decision_hash"],
                "question": event.get("question"),
                "thread_id": agent.get("thread_id"),
                "approvals": [i.get("tool") for i in agent.get("interrupts", [])],
                "summary": agent.get("final_text"),
            }
    return {}


def _count(values) -> dict[str, int]:
    out: dict[str, int] = {}
    for value in values:
        if value is None:
            continue
        out[str(value)] = out.get(str(value), 0) + 1
    return out


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "runs/demo")
