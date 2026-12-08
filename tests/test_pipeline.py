"""파이프라인 통합 테스트.

이벤트 재생과 평가 하네스를 LLM 없이 돌린다. 추출 결과는 캐시(data/extract)를 쓰므로
네트워크가 필요 없다. 캐시가 없으면 이 테스트는 건너뛴다.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from jeokgyeok.evaluate import run_evaluation
from jeokgyeok.replay import replay

ROOT = Path(__file__).resolve().parents[1]


def _cache_ready() -> bool:
    caches = list((ROOT / "data" / "extract").glob("*.json"))
    return len(caches) >= 10


pytestmark = pytest.mark.skipif(not _cache_ready(), reason="추출 캐시가 없다. scripts/extract_all.py를 먼저 실행한다.")


def test_replay_without_agent_marks_silence_with_reason(tmp_path):
    out = replay(
        data_dir=ROOT / "data",
        profile_id="a",
        events_path=ROOT / "data" / "events" / "main.jsonl",
        run_root=tmp_path,
        run_agents=False,
        run_id="t-replay",
    )
    results = {r.event_id: r for r in out["results"]}

    # 자격 미달, 이미 제출, 재수집은 침묵한다.
    assert results["E02"].notified is False
    assert results["E02"].status == "ineligible"
    assert results["E05"].notified is False
    assert results["E06"].notified is False
    assert "제출" in results["E06"].reason
    assert results["E13"].notified is False

    # 통과, 판정 불가, 정정은 알림을 만든다.
    assert results["E01"].notified is True
    assert results["E04"].notified is True and results["E04"].question
    assert results["E11"].notified is True and results["E11"].transition == "revision"

    # 사용자 답변 뒤 재판정으로 자격이 확정된다.
    assert results["E12"].status == "eligible"

    # 알림 건수와 침묵 건수 합이 전체 이벤트 수와 같다.
    assert out["summary"]["notified"] + out["summary"]["silent"] == out["summary"]["events"]

    # 감사 로그에 판정 근거와 침묵 사유가 남는다.
    audit = (tmp_path / "t-replay" / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    decisions = [json.loads(line) for line in audit if '"kind": "decision"' in line]
    assert len(decisions) == out["summary"]["events"]
    assert all("notify" in row for row in decisions)
    assert any(row["silent_reason"] for row in decisions)


def test_replay_is_deterministic(tmp_path):
    a = replay(
        data_dir=ROOT / "data", profile_id="a",
        events_path=ROOT / "data" / "events" / "main.jsonl",
        run_root=tmp_path, run_agents=False, run_id="t-a",
    )
    b = replay(
        data_dir=ROOT / "data", profile_id="a",
        events_path=ROOT / "data" / "events" / "main.jsonl",
        run_root=tmp_path, run_agents=False, run_id="t-b",
    )
    hashes_a = [(r.event_id, r.decision_hash, r.notified) for r in a["results"]]
    hashes_b = [(r.event_id, r.decision_hash, r.notified) for r in b["results"]]
    assert hashes_a == hashes_b


def test_evaluation_metrics_meet_documented_targets(tmp_path):
    report = run_evaluation(ROOT, profile_id="a")
    corpus = report["E1_corpus"]
    assert corpus["status_accuracy"] >= 0.95
    assert corpus["alert_precision"] >= 0.9
    assert corpus["silence_accuracy"] >= 0.95

    extraction = report["E2_extraction"]
    assert extraction["gate_relevant_recall"] >= 0.9
    assert extraction["invalid_args_dropped"] >= 0

    e3 = report["E3_end_to_end"]
    assert e3["status_accuracy"] >= 0.9
    assert e3["alert_set_matches"] is True

    assert report["E4_reproducibility"]["mismatch_count"] == 0

    personalization = report["E5_personalization"]
    assert personalization["history_only"]["symmetric_difference"] >= 1
    assert personalization["eligibility_only"]["symmetric_difference"] >= 1
