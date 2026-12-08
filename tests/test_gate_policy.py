"""판정기와 정책 단위 테스트.

LLM을 부르지 않는다. 판정은 순수 함수이고, 이 파일은 그 함수의 계약을 고정한다.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from jeokgyeok.extract import Candidate, finalize
from jeokgyeok.gate import evaluate
from jeokgyeok.ledger import Ledger
from jeokgyeok.policy import apply, decide, reject, stage_of, suppression_key
from jeokgyeok.predicates import validate_args
from jeokgyeok.schema import (
    Document,
    Hardness,
    LedgerEntry,
    Posting,
    Profile,
    Requirement,
    Span,
    Status,
    Tri,
)
from jeokgyeok.spans import locate, verify

NOW = datetime.fromisoformat("2026-12-08T09:00:00+09:00")

TEXT = """2027학년도 예시대학교 일반편입학 모집요강

1. 지원 자격: 4년제 대학에서 2학년 이상 수료한 자로서 평점평균 3.5/4.5 이상인 자
2. 어학 요건: TOEIC 700점 이상
3. 전형 방법: 필답고사 100%
4. 소득 요건: 소득 5구간 이하
5. 접수 기간: 2027년 1월 10일 18:00까지
"""


def make_posting(deadline_days: int = 20, text: str = TEXT) -> Posting:
    return Posting(
        posting_id="T-1",
        title="예시 공고",
        retrieved_at=NOW,
        category="transfer",
        deadline=NOW + timedelta(days=deadline_days),
        region="서울",
        text=text,
        documents=[Document(doc_id="T-1-doc1", kind="text")],
    )


def make_profile(**overrides) -> Profile:
    base = {
        "gpa": {"value": 4.05, "scale": "4.5"},
        "english_tests": {"TOEIC": 735},
        "income_bracket": 4,
        "enrollment": "재학",
        "academic_year": 3,
        "birth_date": "2004-08-29",
        "excluded_exam_types": ["english_only"],
        "home_owned": False,
        "is_household_head": False,
        "degree_level": "학사",
        "documents_ready": ["성적증명서"],
    }
    base.update(overrides)
    from jeokgyeok.schema import Constraint

    return Profile(
        user_id="u1",
        goals=["편입"],
        constraints=[Constraint(key=k, value=v, source="test") for k, v in base.items()],
    )


def req(predicate: str, args: dict, hardness: str = "hard", quote: str | None = None) -> Requirement:
    span = locate(TEXT, quote, "T-1-doc1") if quote else None
    return Requirement(
        requirement_id=f"T-1#{predicate}",
        posting_id="T-1",
        doc_id="T-1-doc1",
        predicate=predicate,
        args=args,
        hardness=Hardness(hardness),
        span=span,
    )


# --------------------------------------------------------------------------
# 스팬
# --------------------------------------------------------------------------


def test_locate_tolerates_whitespace_differences():
    span = locate(TEXT, "평점평균   3.5/4.5   이상인 자", "doc")
    assert span is not None
    assert verify(TEXT, span)
    assert "3.5/4.5" in span.quote


def test_locate_returns_none_when_quote_absent():
    assert locate(TEXT, "존재하지 않는 문장", "doc") is None


# --------------------------------------------------------------------------
# 술어
# --------------------------------------------------------------------------


def test_gpa_conversion_between_scales():
    profile = make_profile(gpa={"value": 91.6, "scale": "100"})
    result = evaluate(make_posting(), [req("gpa_min", {"min": 3.5, "scale": "4.5"}, quote="평점평균 3.5/4.5 이상인 자")], profile, now=NOW)
    assert result.status == Status.ELIGIBLE


def test_english_score_below_threshold_fails():
    profile = make_profile()
    decision = evaluate(make_posting(), [req("english_test_min", {"test": "TOEIC", "min": 800}, quote="TOEIC 700점 이상")], profile, now=NOW)
    assert decision.status == Status.INELIGIBLE
    assert decision.failed[0].predicate == "english_test_min"


def test_missing_income_amount_yields_undetermined_and_one_question():
    profile = make_profile()
    decision = evaluate(
        make_posting(),
        [req("income_threshold_krw", {"max_krw": 3864000, "basis": "기준 중위소득"})],
        profile,
        now=NOW,
    )
    assert decision.status == Status.UNDETERMINED
    assert decision.question is not None
    assert "3864000" in decision.question


def test_or_group_passes_when_one_alternative_holds():
    profile = make_profile(english_tests={"TOEIC": 735, "TEPS": 327})
    text = "3. 어학 요건: TOEIC 750점 이상 또는 TEPS 300점 이상"
    posting = make_posting(text=text)
    reqs = [
        Requirement(
            requirement_id="T-1#a", posting_id="T-1", doc_id="T-1-doc1",
            predicate="english_test_min", args={"test": "TOEIC", "min": 750},
            hardness=Hardness.HARD, span=locate(text, "TOEIC 750점 이상 또는 TEPS 300점 이상", "T-1-doc1"),
        ),
        Requirement(
            requirement_id="T-1#b", posting_id="T-1", doc_id="T-1-doc1",
            predicate="english_test_min", args={"test": "TEPS", "min": 300},
            hardness=Hardness.HARD, span=locate(text, "TOEIC 750점 이상 또는 TEPS 300점 이상", "T-1-doc1"),
        ),
    ]
    decision = evaluate(posting, reqs, profile, now=NOW)
    assert decision.status == Status.ELIGIBLE


def test_or_group_with_unknown_alternative_is_undetermined():
    profile = make_profile()
    text = "3. 어학 요건: TOEIC 750점 이상 또는 TEPS 300점 이상"
    posting = make_posting(text=text)
    reqs = [
        Requirement(
            requirement_id="T-1#a", posting_id="T-1", doc_id="T-1-doc1",
            predicate="english_test_min", args={"test": "TOEIC", "min": 750},
            hardness=Hardness.HARD, span=locate(text, "TOEIC 750점 이상 또는 TEPS 300점 이상", "T-1-doc1"),
        ),
        Requirement(
            requirement_id="T-1#b", posting_id="T-1", doc_id="T-1-doc1",
            predicate="english_test_min", args={"test": "TEPS", "min": 300},
            hardness=Hardness.HARD, span=locate(text, "TOEIC 750점 이상 또는 TEPS 300점 이상", "T-1-doc1"),
        ),
    ]
    decision = evaluate(posting, reqs, profile, now=NOW)
    assert decision.status == Status.UNDETERMINED
    # 같은 그룹은 확인 목록에 한 번만 올라간다.
    assert len(decision.unknown) == 1


def test_soft_failure_is_warning_not_rejection():
    profile = make_profile()
    posting = make_posting(text="지역: 부산")
    posting.region = "부산"
    decision = evaluate(
        posting,
        [req("region_in", {"allowed": ["서울"]}, hardness="soft", quote=None)],
        profile,
        now=NOW,
    )
    assert decision.status == Status.ELIGIBLE
    assert decision.warnings


def test_empty_requirements_is_undetermined():
    decision = evaluate(make_posting(), [], make_profile(), now=NOW)
    assert decision.status == Status.UNDETERMINED


def test_decision_hash_is_stable_and_profile_sensitive():
    posting = make_posting()
    reqs = [req("gpa_min", {"min": 3.5, "scale": "4.5"}, quote="평점평균 3.5/4.5 이상인 자")]
    a1 = evaluate(posting, reqs, make_profile(), now=NOW)
    a2 = evaluate(posting, reqs, make_profile(), now=NOW)
    b = evaluate(posting, reqs, make_profile(gpa={"value": 2.0, "scale": "4.5"}), now=NOW)
    assert a1.decision_hash == a2.decision_hash
    assert a1.decision_hash != b.decision_hash


def test_deadline_passed_is_ineligible():
    decision = evaluate(make_posting(deadline_days=-1), [], make_profile(), now=NOW)
    assert decision.status == Status.INELIGIBLE
    assert decision.failed[0].predicate == "deadline_after"


# --------------------------------------------------------------------------
# 인자 검증
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "predicate,args",
    [
        ("academic_year_in", {"allowed": ["3학년 편입"]}),
        ("income_bracket_max", {"max_bracket": 42}),
        ("english_test_min", {"test": "TOEIC", "min": "칠백"}),
        ("credits_min", {"min": 0}),
    ],
)
def test_invalid_args_are_rejected(predicate, args):
    assert validate_args(predicate, args) is None


def test_docs_required_is_always_soft_and_listed():
    posting = make_posting()
    cands = [
        Candidate(predicate="docs_required", args={"docs": ["성적증명서", "재학증명서"]}, quote="5. 접수 기간: 2027년 1월 10일 18:00까지"),
    ]
    reqs, dropped = finalize(posting, cands)
    assert len(reqs) == 1
    assert reqs[0].hardness == Hardness.SOFT
    assert reqs[0].args["docs"] == ["성적증명서", "재학증명서"]


def test_requirement_without_source_quote_is_dropped():
    posting = make_posting()
    cands = [Candidate(predicate="gpa_min", args={"min": 3.5, "scale": "4.5"}, quote="존재하지 않는 문장")]
    reqs, dropped = finalize(posting, cands)
    assert reqs == []
    assert dropped[0]["reason"] == "span_not_found"


# --------------------------------------------------------------------------
# 정책
# --------------------------------------------------------------------------


def test_same_decision_is_not_notified_twice():
    posting = make_posting()
    profile = make_profile()
    entry = LedgerEntry(posting_id=posting.posting_id)
    decision = evaluate(posting, [req("gpa_min", {"min": 3.5, "scale": "4.5"}, quote="평점평균 3.5/4.5 이상인 자")], profile, ledger=entry, now=NOW)
    first = decide(entry, decision, posting, NOW)
    apply(entry, first, decision, NOW)
    second = decide(entry, decision, posting, NOW)
    assert first.notify is True
    assert second.notify is False
    assert "바뀌지 않았다" in second.reason


def test_submitted_posting_is_silent():
    posting = make_posting()
    entry = LedgerEntry(posting_id=posting.posting_id, submitted=True)
    decision = evaluate(posting, [], make_profile(), ledger=entry, now=NOW)
    transition = decide(entry, decision, posting, NOW)
    assert transition.notify is False
    assert "제출" in transition.reason


def test_rejected_posting_respects_cooldown():
    posting = make_posting()
    entry = LedgerEntry(posting_id=posting.posting_id)
    decision = evaluate(posting, [], make_profile(), now=NOW)
    reject(entry, NOW, "이번에는 넘긴다")
    transition = decide(entry, decision, posting, NOW + timedelta(days=3))
    assert transition.notify is False
    later = decide(entry, decision, posting, NOW + timedelta(days=8))
    assert later.notify is True


def test_closing_stage_notifies_once():
    posting = make_posting(deadline_days=2)
    entry = LedgerEntry(posting_id=posting.posting_id)
    reqs = [req("gpa_min", {"min": 3.5, "scale": "4.5"}, quote="평점평균 3.5/4.5 이상인 자")]
    decision = evaluate(posting, reqs, make_profile(), now=NOW)
    transition = decide(entry, decision, posting, NOW)
    assert transition.kind == "closing"
    apply(entry, transition, decision, NOW)
    again = decide(entry, decision, posting, NOW)
    assert again.notify is False
    assert stage_of(posting, NOW) == "closing"


def test_revision_notifies_with_new_hash_once():
    posting = make_posting()
    entry = LedgerEntry(posting_id=posting.posting_id)
    decision = evaluate(posting, [], make_profile(), now=NOW)
    first = decide(entry, decision, posting, NOW, content_changed=True, revision_note="마감 연장")
    apply(entry, first, decision, NOW)
    assert first.notify is True and first.kind == "revision"
    second = decide(entry, decision, posting, NOW, content_changed=True, revision_note="마감 연장")
    assert second.notify is False


def test_ledger_round_trip(tmp_path):
    path = tmp_path / "ledger.json"
    ledger = Ledger(path)
    entry = ledger.get("T-1")
    entry.submitted = True
    ledger.save()
    reloaded = Ledger(path)
    assert reloaded.get("T-1").submitted is True
