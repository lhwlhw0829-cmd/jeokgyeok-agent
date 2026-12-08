"""평가 하네스.

측정 항목:
  E1 합성 코퍼스 40건에서 판정과 알림의 정확도 (구성상 정답이 알려진 표본)
  E2 실제형 공고 10건에서 요건 추출의 재현율·정밀도 (사람이 읽고 붙인 정답 대비)
  E3 실제형 공고 10건에서 최종 판정 일치
  E4 재현성: 같은 입력 2회 실행 시 판정 해시 불일치 수
  E5 개인화: 프로필 축을 하나씩 바꿨을 때 알림 집합의 대칭차
  E6 비용: 추출·실행 1회당 토큰 비용

수치와 함께 표본 크기를 남긴다. 표본이 작으면 신뢰구간을 붙이고 일반화하지 않는다.
"""

from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any

from .extract import extract_requirements
from .gate import evaluate
from .ledger import Ledger
from .normalize import load_posting, load_postings, load_profile
from .policy import decide
from .schema import Hardness, LedgerEntry, Posting, Profile, Requirement
from .spans import locate

NOW = datetime.fromisoformat("2026-12-08T09:00:00+09:00")


def _wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1 + z * z / n
    centre = p + z * z / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((centre - margin) / denom, (centre + margin) / denom)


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


# --------------------------------------------------------------------------
# E1 합성 코퍼스
# --------------------------------------------------------------------------


def _requirements_from_corpus(row: dict) -> list[Requirement]:
    reqs = []
    doc_id = f"{row['posting_id']}-doc1"
    for i, item in enumerate(row["requirements"], start=1):
        span = locate(row["text"], item["quote"], doc_id)
        reqs.append(
            Requirement(
                requirement_id=f"{row['posting_id']}#r{i:02d}",
                posting_id=row["posting_id"],
                doc_id=doc_id,
                predicate=item["predicate"],
                args=item["args"],
                hardness=Hardness(item.get("hardness", "hard")),
                span=span,
            )
        )
    return reqs


def e1_corpus(root: Path, profile: Profile, commute: dict[str, int]) -> dict[str, Any]:
    rows = [json.loads(line) for line in (root / "data" / "corpus" / "synthetic.jsonl").read_text(encoding="utf-8").splitlines() if line]
    status_hits = 0
    alert_tp = alert_fp = alert_fn = silence_tp = silence_fp = 0
    details = []
    for row in rows:
        posting = Posting.model_validate({k: v for k, v in row.items() if k not in ("requirements", "expected")})
        reqs = _requirements_from_corpus(row)
        decision = evaluate(posting, reqs, profile, now=NOW, commute_minutes=commute)
        transition = decide(LedgerEntry(posting_id=posting.posting_id), decision, posting, NOW)
        want = row["expected"]
        status_ok = decision.status.value == want or want == "expired"
        status_hits += int(status_ok)
        want_alert = want == "eligible"
        if want_alert and transition.notify:
            alert_tp += 1
        elif want_alert and not transition.notify:
            alert_fn += 1
        elif not want_alert and transition.notify:
            alert_fp += 1
        else:
            silence_tp += 1
        details.append(
            {
                "posting_id": posting.posting_id,
                "expected": want,
                "status": decision.status.value,
                "notified": transition.notify,
                "reason": transition.reason,
            }
        )
    n = len(rows)
    precision = alert_tp / (alert_tp + alert_fp) if alert_tp + alert_fp else 1.0
    recall = alert_tp / (alert_tp + alert_fn) if alert_tp + alert_fn else 1.0
    silence = silence_tp / (silence_tp + silence_fp) if silence_tp + silence_fp else 1.0
    return {
        "n": n,
        "status_accuracy": round(status_hits / n, 4),
        "alert_precision": round(precision, 4),
        "alert_recall": round(recall, 4),
        "alert_precision_ci": [round(x, 3) for x in _wilson(alert_tp, alert_tp + alert_fp)],
        "silence_accuracy": round(silence, 4),
        "silence_ci": [round(x, 3) for x in _wilson(silence_tp, silence_tp + silence_fp)],
        "tp": alert_tp, "fp": alert_fp, "fn": alert_fn, "tn": silence_tp,
        "details": details,
    }


# --------------------------------------------------------------------------
# E2/E3 실제형 공고
# --------------------------------------------------------------------------


def _gold_keys(path: Path) -> dict[str, set[str]]:
    gold = json.loads(path.read_text(encoding="utf-8"))
    return {pid: {_key(item["predicate"], item["args"]) for item in items} for pid, items in gold.items()}


def e2_extraction(root: Path, postings: list[Posting]) -> dict[str, Any]:
    gold = json.loads((root / "data" / "labels" / "realistic_gold.json").read_text(encoding="utf-8"))
    total_gold = hit = extra = extra_docs = gate_relevant_hit = gate_relevant_total = 0
    invalid_drops = span_drops = 0
    per_posting = []
    for posting in postings:
        reqs, dropped, usage = extract_requirements(posting, root / "data" / "extract")
        found = {_key(r.predicate, r.args) for r in reqs}
        want = {_key(item["predicate"], item["args"]) for item in gold.get(posting.posting_id, [])}
        total_gold += len(want)
        hit += len(want & found)
        extra += len(found - want)
        extra_docs += len([k for k in (found - want) if "docs_required" in k])
        g_total = len([k for k in want if "docs_required" not in k])
        g_hit = len([k for k in (want & found) if "docs_required" not in k])
        gate_relevant_total += g_total
        gate_relevant_hit += g_hit
        invalid_drops += sum(1 for d in dropped if d.get("reason") == "invalid_args")
        span_drops += sum(1 for d in dropped if d.get("reason") == "span_not_found")
        per_posting.append(
            {
                "posting_id": posting.posting_id,
                "found": len(found),
                "gold": len(want),
                "hit": len(want & found),
                "extra": len(found - want),
                "invalid_drops": sum(1 for d in dropped if d.get("reason") == "invalid_args"),
                "span_drops": sum(1 for d in dropped if d.get("reason") == "span_not_found"),
                "usd": usage.get("usd"),
            }
        )
    return {
        "n_postings": len(postings),
        "gold_total": total_gold,
        "recall": round(hit / total_gold, 4) if total_gold else 0.0,
        "recall_ci": [round(x, 3) for x in _wilson(hit, total_gold)],
        "extra": {
            "total": extra,
            "docs_wording": extra_docs,
            "gate_relevant": extra - extra_docs,
        },
        "gate_relevant_recall": round(gate_relevant_hit / gate_relevant_total, 4) if gate_relevant_total else 0.0,
        "invalid_args_dropped": invalid_drops,
        "span_not_found": span_drops,
        "cost_usd": round(sum(p["usd"] or 0 for p in per_posting), 6),
        "per_posting": per_posting,
    }


def e3_end_to_end(root: Path, postings: list[Posting], profile: Profile, commute: dict[str, int],
                  expected_path: Path, ledger_seed: Ledger) -> dict[str, Any]:
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    rows = []
    hits = 0
    alert_ids, expected_alerts = [], []
    for posting in postings:
        reqs, _, _ = extract_requirements(posting, root / "data" / "extract")
        entry = ledger_seed.get(posting.posting_id)
        decision = evaluate(posting, reqs, profile, ledger=entry, now=NOW, commute_minutes=commute)
        transition = decide(entry, decision, posting, NOW)
        want = expected.get(posting.posting_id)
        ok = decision.status.value == want
        hits += int(ok)
        if transition.notify:
            alert_ids.append(posting.posting_id)
        if want in {"eligible", "undetermined"} and not entry.submitted:
            expected_alerts.append(posting.posting_id)
        rows.append(
            {
                "posting_id": posting.posting_id,
                "expected": want,
                "status": decision.status.value,
                "notified": transition.notify,
                "reason": transition.reason,
                "decision_hash": decision.decision_hash,
            }
        )
    return {
        "n": len(postings),
        "status_accuracy": round(hits / len(postings), 4),
        "alerts": alert_ids,
        "expected_alerts": expected_alerts,
        "alert_set_matches": sorted(alert_ids) == sorted(expected_alerts),
        "rows": rows,
    }


# --------------------------------------------------------------------------
# E4 재현성
# --------------------------------------------------------------------------


def e4_reproducibility(root: Path, postings: list[Posting], profile: Profile, commute: dict[str, int]) -> dict[str, Any]:
    mismatches = []
    for posting in postings:
        reqs, _, _ = extract_requirements(posting, root / "data" / "extract")
        a = evaluate(posting, reqs, profile, now=NOW, commute_minutes=commute)
        b = evaluate(posting, reqs, profile, now=NOW, commute_minutes=commute)
        if a.decision_hash != b.decision_hash:
            mismatches.append(posting.posting_id)
    return {"runs": 2 * len(postings), "mismatches": mismatches, "mismatch_count": len(mismatches)}


# --------------------------------------------------------------------------
# E5 개인화
# --------------------------------------------------------------------------


def _alert_set(postings: list[Posting], profile: Profile, commute: dict[str, int],
               ledger: Ledger) -> set[str]:
    out = set()
    for posting in postings:
        reqs, _, _ = extract_requirements(posting, Path(__file__).resolve().parents[2] / "data" / "extract")
        entry = ledger.get(posting.posting_id)
        decision = evaluate(posting, reqs, profile, ledger=entry, now=NOW, commute_minutes=commute)
        transition = decide(entry, decision, posting, NOW)
        if transition.notify:
            out.add(posting.posting_id)
    return out


def e5_personalization(root: Path, postings: list[Posting], commute: dict[str, int]) -> dict[str, Any]:
    a = load_profile(root / "data" / "profile" / "a.json")
    c = load_profile(root / "data" / "profile" / "c.json")
    d = load_profile(root / "data" / "profile" / "d.json")

    base = _alert_set(postings, a, commute, Ledger(root / "data" / "ledger_initial.json"))
    history = Ledger()
    for pid in ("CT-DACON-2026", "CT-AI-VOUCHER-2027"):
        entry = history.get(pid)
        entry.submitted = True
        entry.state = entry.state.__class__.SUBMITTED
    history_alerts = _alert_set(postings, a, commute, history)
    eligibility = _alert_set(postings, c, commute, Ledger(root / "data" / "ledger_initial.json"))
    goal = _alert_set(postings, d, commute, Ledger(root / "data" / "ledger_initial.json"))

    def diff(x: set[str], y: set[str]) -> dict[str, list[str]]:
        return {"added": sorted(y - x), "removed": sorted(x - y), "symmetric_difference": len(x ^ y)}

    return {
        "baseline": sorted(base),
        "history_only": diff(base, history_alerts),
        "eligibility_only": diff(base, eligibility),
        "goal_only": diff(base, goal),
    }


# --------------------------------------------------------------------------
# 전체
# --------------------------------------------------------------------------


def run_evaluation(root: str | Path, profile_id: str = "a") -> dict[str, Any]:
    root = Path(root)
    commute = json.loads((root / "data" / "profile" / "commute.json").read_text(encoding="utf-8"))["minutes"]
    profile = load_profile(root / "data" / "profile" / f"{profile_id}.json")
    postings = load_postings(root / "data" / "postings")

    e1 = e1_corpus(root, profile, commute)
    e2 = e2_extraction(root, postings)
    e3 = e3_end_to_end(
        root, postings, profile, commute,
        root / "data" / "labels" / "realistic_expected.json",
        Ledger(root / "data" / "ledger_initial.json"),
    )
    e4 = e4_reproducibility(root, postings, profile, commute)
    e5 = e5_personalization(root, postings, commute)

    report = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "profile": profile_id,
        "E1_corpus": {k: v for k, v in e1.items() if k != "details"},
        "E2_extraction": e2,
        "E3_end_to_end": {k: v for k, v in e3.items() if k != "rows"},
        "E4_reproducibility": e4,
        "E5_personalization": e5,
        "details": {"e1": e1["details"], "e3": e3["rows"]},
    }
    out = root / "runs" / "evaluation.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
