"""공고 전체에 대해 요건을 추출하고 캐시에 고정한다.

실행: PYTHONPATH=src python scripts/extract_all.py [--live]
--live를 주면 캐시를 무시하고 다시 부른다. 기본은 캐시가 있으면 그대로 쓴다.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from jeokgyeok.extract import extract_requirements, load_or_extract
from jeokgyeok.llm import estimate_cost, load_env
from jeokgyeok.normalize import load_postings

ROOT = Path(__file__).resolve().parents[1]


def _norm(value):
    if isinstance(value, dict):
        return {k: _norm(v) for k, v in value.items() if k != "basis"}
    if isinstance(value, list):
        return sorted(_norm(v) for v in value)
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _key(predicate: str, args: dict) -> str:
    return json.dumps([predicate, _norm(args)], sort_keys=True, ensure_ascii=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--live", action="store_true")
    args = ap.parse_args()

    load_env(ROOT.parent / ".env", ROOT / ".env")
    postings = load_postings(ROOT / "data" / "postings")
    gold = json.loads((ROOT / "data" / "labels" / "realistic_gold.json").read_text(encoding="utf-8"))

    total_usd = 0.0
    summary = []
    for posting in postings:
        reqs, dropped, usage = extract_requirements(posting, ROOT / "data" / "extract", live=args.live)
        total_usd += float(usage.get("usd", 0.0) or 0.0)
        found_keys = [(r.predicate, r.args) for r in reqs]
        want_keys = [(g["predicate"], g["args"]) for g in gold.get(posting.posting_id, [])]
        found = {_key(*k) for k in found_keys}
        want = {_key(*k) for k in want_keys}
        print(f"\n## {posting.posting_id}  요건 {len(reqs)}건 (드롭 {len(dropped)}건)")
        for r in reqs:
            mark = "gold" if _key(r.predicate, r.args) in want else "extra"
            print(f"  [{mark:5}] {r.predicate:22} {json.dumps(r.args, ensure_ascii=False)}")
        for d in dropped:
            print(f"  [drop ] {d['reason']:18} {d['candidate']['predicate']}")
        missing = want - found
        for m in sorted(missing):
            print(f"  [MISS ] {json.loads(m)[0]} {json.dumps(json.loads(m)[1], ensure_ascii=False)}")
        summary.append(
            {
                "posting_id": posting.posting_id,
                "extracted": len(reqs),
                "dropped": len(dropped),
                "gold": len(want),
                "gold_hit": len(want & found),
                "extra": len(found - want),
                "missing": len(missing),
            }
        )

    print("\n== 요약 ==")
    hit = sum(s["gold_hit"] for s in summary)
    gold_total = sum(s["gold"] for s in summary)
    extra = sum(s["extra"] for s in summary)
    print(f"정답 요건 {gold_total}건 중 {hit}건 회수, 추가 추출 {extra}건, 누락 {gold_total - hit}건")
    print(f"추출 비용 합계: ${total_usd:.5f}")
    (ROOT / "runs").mkdir(exist_ok=True)
    (ROOT / "runs" / "extraction_report.json").write_text(
        json.dumps({"postings": summary, "cost_usd": round(total_usd, 6)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
