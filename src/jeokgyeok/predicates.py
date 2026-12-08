"""술어 레지스트리.

판정은 LLM이 아니라 이 파일의 순수 함수가 한다. 각 술어는 참·거짓·알 수 없음
중 하나를 돌려주고, 왜 그런지와 어떤 프로필 값을 읽었는지를 함께 남긴다.
같은 (프로필, 공고, 시각) 입력에는 항상 같은 출력이 나온다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Any, Callable

from .schema import Hardness, LedgerEntry, Posting, Profile, Requirement, Tri


@dataclass
class EvalContext:
    now: datetime
    posting: Posting
    ledger: LedgerEntry | None = None
    commute_minutes: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Outcome:
    result: Tri
    reason: str
    detail: dict[str, Any] = field(default_factory=dict)


def _fmt(dt: datetime | date | None) -> str:
    if dt is None:
        return "없음"
    if isinstance(dt, datetime):
        return dt.strftime("%Y-%m-%d %H:%M")
    return dt.strftime("%Y-%m-%d")


# --------------------------------------------------------------------------
# 술어 구현
# --------------------------------------------------------------------------


def _deadline_after(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    deadline = ctx.posting.deadline
    if deadline is None:
        return Outcome(Tri.UNKNOWN, "공고문에서 마감 시각을 찾지 못했다", {})
    if ctx.now <= deadline:
        remain = (deadline - ctx.now).days
        return Outcome(
            Tri.TRUE,
            f"마감 {_fmt(deadline)} (남은 {remain}일)",
            {"deadline": deadline.isoformat(), "days_left": remain},
        )
    return Outcome(Tri.FALSE, f"마감 {_fmt(deadline)} 경과", {"deadline": deadline.isoformat()})


def _exam_type_not_in(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    types = list(args.get("types") or [])
    if not types:
        return Outcome(Tri.UNKNOWN, "공고의 전형 방식을 추출하지 못했다", {})
    excluded = profile.get("excluded_exam_types")
    if excluded is None:
        return Outcome(Tri.UNKNOWN, "사용자가 제외한 전형 목록이 프로필에 없다", {"types": types})
    hit = [t for t in types if t in excluded]
    if hit:
        return Outcome(
            Tri.FALSE,
            f"제외 전형에 해당: {', '.join(hit)}",
            {"types": types, "excluded_hit": hit},
        )
    return Outcome(Tri.TRUE, f"제외 전형 아님: {', '.join(types)}", {"types": types})


def _gpa_min(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    need = args.get("min")
    scale = str(args.get("scale", "4.5"))
    raw = profile.get("gpa")
    if raw is None:
        return Outcome(Tri.UNKNOWN, "성적 값이 프로필에 없다", {"required": need, "scale": scale})
    if isinstance(raw, dict):
        value = float(raw.get("value"))
        own_scale = str(raw.get("scale", "4.5"))
    else:
        value, own_scale = float(raw), "4.5"
    if need is None:
        return Outcome(Tri.UNKNOWN, "요건의 최소 학점이 비어 있다", {})
    converted = _convert_gpa(value, own_scale, scale)
    ok = converted >= float(need) - 1e-9
    reason = f"학점 {converted:.2f}/{scale} 기준 {need} 이상" if ok else (
        f"학점 {converted:.2f}/{scale} < 요건 {need}"
    )
    detail = {"value": value, "own_scale": own_scale, "converted": round(converted, 3),
              "required": need, "scale": scale}
    return Outcome(Tri.TRUE if ok else Tri.FALSE, reason, detail)


def _convert_gpa(value: float, own: str, target: str) -> float:
    """만점 체계가 다르면 비례로 환산한다. 근사값이며 판정 사유에 남긴다."""
    if own == target:
        return value
    table = {"4.5": 4.5, "4.3": 4.3, "100": 100.0, "4.0": 4.0}
    if own in table and target in table:
        return value * table[target] / table[own]
    return value


def _income_bracket_max(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    limit = args.get("max_bracket")
    own = profile.get("income_bracket")
    if own is None:
        return Outcome(Tri.UNKNOWN, "소득 구간이 프로필에 없다", {"required": limit})
    if limit is None:
        return Outcome(Tri.UNKNOWN, "요건의 소득 구간 상한이 비어 있다", {})
    ok = int(own) <= int(limit)
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        f"소득 {own}구간 {'<=' if ok else '>'} 상한 {limit}구간",
        {"own": own, "limit": limit},
    )


def _income_threshold_krw(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    limit = args.get("max_krw")
    own = profile.get("income_recognized_krw")
    basis = args.get("basis") or "기준 중위소득"
    if own is None:
        return Outcome(
            Tri.UNKNOWN,
            f"공고는 '{basis}' 금액 기준인데 프로필에 월 소득인정액이 없다",
            {"required_krw": limit, "basis": basis},
        )
    if limit is None:
        return Outcome(Tri.UNKNOWN, "요건의 소득 금액이 비어 있다", {})
    ok = int(own) <= int(limit)
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        f"월 소득인정액 {int(own):,}원 {'<=' if ok else '>'} 기준 {int(limit):,}원",
        {"own_krw": own, "limit_krw": limit},
    )


def _enrollment_in(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    allowed = list(args.get("allowed") or [])
    own = profile.get("enrollment")
    if own is None:
        return Outcome(Tri.UNKNOWN, "재학 상태가 프로필에 없다", {"allowed": allowed})
    if not allowed:
        return Outcome(Tri.UNKNOWN, "요건의 허용 재학 상태가 비어 있다", {})
    ok = own in allowed
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        f"재학 상태 '{own}' {'∈' if ok else '∉'} {allowed}",
        {"own": own, "allowed": allowed},
    )


def _academic_year_in(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    allowed = list(args.get("allowed") or [])
    own = profile.get("academic_year")
    if own is None:
        return Outcome(Tri.UNKNOWN, "학년 정보가 프로필에 없다", {"allowed": allowed})
    ok = int(own) in [int(x) for x in allowed]
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        f"{own}학년 {'∈' if ok else '∉'} {allowed}",
        {"own": own, "allowed": allowed},
    )


def _academic_year_min(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    need = args.get("min")
    own = profile.get("academic_year")
    if own is None:
        return Outcome(Tri.UNKNOWN, "학년 정보가 프로필에 없다", {"required": need})
    if need is None:
        return Outcome(Tri.UNKNOWN, "요건의 최소 학년이 비어 있다", {})
    ok = int(own) >= int(need)
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        f"{own}학년 {'>=' if ok else '<'} 기준 {need}학년 이상",
        {"own": own, "required": need},
    )


def _credits_min(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    need = args.get("min")
    own = profile.get("credits_earned")
    if own is None:
        return Outcome(Tri.UNKNOWN, "이수 학점이 프로필에 없다", {"required": need})
    if need is None:
        return Outcome(Tri.UNKNOWN, "요건의 최소 학점이 비어 있다", {})
    ok = float(own) >= float(need)
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        f"이수 {own}학점 {'>=' if ok else '<'} 기준 {need}학점",
        {"own": own, "required": need},
    )


def _english_test_min(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    test = str(args.get("test") or "").upper()
    need = args.get("min")
    scores = profile.get("english_tests") or {}
    if not test or need is None:
        return Outcome(Tri.UNKNOWN, "요건의 어학 시험·점수가 비어 있다", {})
    if test not in scores:
        have = ", ".join(f"{k} {v}" for k, v in scores.items()) or "없음"
        return Outcome(
            Tri.UNKNOWN,
            f"{test} 점수가 없다(보유: {have}). 시험 간 환산표가 공고에 없다",
            {"required_test": test, "required": need, "have": scores},
        )
    own = float(scores[test])
    ok = own >= float(need)
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        f"{test} {int(own)}점 {'>=' if ok else '<'} 기준 {need}점",
        {"own": own, "required": need, "test": test},
    )


def _age_at(profile: Profile, now: datetime) -> int | None:
    raw = profile.get("birth_date")
    if not raw:
        return None
    born = date.fromisoformat(str(raw)[:10])
    return now.date().year - born.year - ((now.date().month, now.date().day) < (born.month, born.day))


def _age_max(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    limit = args.get("max")
    age = _age_at(profile, ctx.now)
    if age is None:
        return Outcome(Tri.UNKNOWN, "생년월일이 프로필에 없다", {"required": limit})
    if limit is None:
        return Outcome(Tri.UNKNOWN, "요건의 연령 상한이 비어 있다", {})
    ok = age <= int(limit)
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        f"만 {age}세 {'<=' if ok else '>'} 상한 만 {limit}세",
        {"own": age, "limit": limit},
    )


def _age_min(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    limit = args.get("min")
    age = _age_at(profile, ctx.now)
    if age is None:
        return Outcome(Tri.UNKNOWN, "생년월일이 프로필에 없다", {"required": limit})
    if limit is None:
        return Outcome(Tri.UNKNOWN, "요건의 연령 하한이 비어 있다", {})
    ok = age >= int(limit)
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        f"만 {age}세 {'>=' if ok else '<'} 하한 만 {limit}세",
        {"own": age, "limit": limit},
    )


def _degree_level_in(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    allowed = list(args.get("allowed") or [])
    own = profile.get("degree_level")
    if own is None:
        return Outcome(Tri.UNKNOWN, "학위 과정이 프로필에 없다", {"allowed": allowed})
    ok = own in allowed
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        f"학위 '{own}' {'∈' if ok else '∉'} {allowed}",
        {"own": own, "allowed": allowed},
    )


def _household_head(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    require = bool(args.get("require", True))
    own = profile.get("is_household_head")
    if own is None:
        return Outcome(Tri.UNKNOWN, "세대주 여부가 프로필에 없다", {"require": require})
    ok = (bool(own) == require) or not require
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        f"세대주 여부 {bool(own)} (요건 {require})",
        {"own": bool(own), "require": require},
    )


def _home_owned(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    own = profile.get("home_owned")
    if own is None:
        return Outcome(Tri.UNKNOWN, "주택 소유 여부가 프로필에 없다", {})
    ok = not bool(own)
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        "무주택" if ok else "주택 소유자",
        {"own": bool(own)},
    )


def _region_in(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    allowed = list(args.get("allowed") or [])
    region = ctx.posting.region
    if region is None:
        return Outcome(Tri.UNKNOWN, "공고의 지역이 비어 있다", {"allowed": allowed})
    if not allowed:
        return Outcome(Tri.UNKNOWN, "요건의 허용 지역이 비어 있다", {})
    ok = any(region.startswith(a) or a.startswith(region) for a in allowed)
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        f"지역 '{region}' {'∈' if ok else '∉'} {allowed}",
        {"own": region, "allowed": allowed},
    )


def _commute_max_minutes(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    limit = args.get("max")
    region = ctx.posting.region
    if region is None or limit is None:
        return Outcome(Tri.UNKNOWN, "지역 또는 기준 시간이 비어 있다", {})
    minutes = ctx.commute_minutes.get(region)
    if minutes is None:
        return Outcome(Tri.UNKNOWN, f"'{region}'까지 통근 시간 표가 없다", {"region": region})
    ok = minutes <= int(limit)
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        f"통근 {minutes}분 {'<=' if ok else '>'} 기준 {limit}분",
        {"own": minutes, "limit": limit, "region": region},
    )


def _schedule_free(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    raw_start, raw_end = args.get("start"), args.get("end")
    if not raw_start or not raw_end:
        return Outcome(Tri.UNKNOWN, "일정의 시작·종료가 비어 있다", {})
    try:
        start = datetime.fromisoformat(str(raw_start))
        end = datetime.fromisoformat(str(raw_end))
    except ValueError:
        return Outcome(Tri.UNKNOWN, "일정 시각 형식을 해석할 수 없다", {"raw": [raw_start, raw_end]})
    clashes = [
        s.id for s in profile.schedule
        if s.fixed and s.start < end and start < s.end
    ]
    if clashes:
        return Outcome(
            Tri.FALSE,
            f"고정 일정과 겹침: {', '.join(clashes[:3])}",
            {"clashes": clashes},
        )
    return Outcome(Tri.TRUE, "고정 일정과 겹치지 않음", {})


def _not_already_submitted(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    if ctx.ledger is None:
        return Outcome(Tri.TRUE, "장부에 제출 이력 없음", {})
    if ctx.ledger.submitted:
        return Outcome(Tri.FALSE, "이미 제출 완료로 표시된 건", {"submitted": True})
    return Outcome(Tri.TRUE, "장부에 제출 이력 없음", {})


def _major_related(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    allowed = [str(x).lower() for x in (args.get("allowed_keywords") or [])]
    major = str(profile.get("major") or "")
    if not allowed or not major:
        return Outcome(Tri.UNKNOWN, "전공 또는 허용 키워드가 비어 있다", {"allowed": allowed})
    hit = [k for k in allowed if k and k in major.lower()]
    ok = bool(hit)
    return Outcome(
        Tri.TRUE if ok else Tri.FALSE,
        f"전공 '{major}' {'관련' if ok else '무관'}",
        {"own": major, "hit": hit},
    )


def _docs_required(profile: Profile, args: dict[str, Any], ctx: EvalContext) -> Outcome:
    docs = list(args.get("docs") or [])
    have = set(profile.get("documents_ready") or [])
    missing = [d for d in docs if d not in have]
    return Outcome(
        Tri.TRUE,
        f"제출서류 {len(docs)}건 중 {len(docs) - len(missing)}건 보유",
        {"docs": docs, "missing": missing},
    )


# --------------------------------------------------------------------------
# 레지스트리
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class PredicateSpec:
    name: str
    label: str
    args: dict[str, str]
    default_hardness: Hardness
    question_priority: int
    question_template: str
    fn: Callable[[Profile, dict[str, Any], EvalContext], Outcome]


SPECS: tuple[PredicateSpec, ...] = (
    PredicateSpec(
        "deadline_after", "마감 전", {}, Hardness.HARD, 99,
        "마감 시각을 알려 주시면 판정을 마칩니다.", _deadline_after,
    ),
    PredicateSpec(
        "exam_type_not_in", "제외 전형 아님", {"types": "전형 방식 코드 목록"},
        Hardness.HARD, 60,
        "이 공고의 전형 방식({types})을 제외 목록에 넣을지 알려 주세요.",
        _exam_type_not_in,
    ),
    PredicateSpec(
        "gpa_min", "최소 학점", {"min": "숫자", "scale": "만점(4.5/4.3/100)"},
        Hardness.HARD, 30,
        "환산 기준이 다른 만점 체계입니다. {scale} 기준 환산 학점을 알려 주세요.",
        _gpa_min,
    ),
    PredicateSpec(
        "income_bracket_max", "소득 구간 상한", {"max_bracket": "1~10 정수"},
        Hardness.HARD, 20,
        "소득 구간 {max_bracket}구간 이하 요건입니다. 현재 구간을 확인해 주세요.",
        _income_bracket_max,
    ),
    PredicateSpec(
        "income_threshold_krw", "소득 금액 상한",
        {"max_krw": "원 단위 정수", "basis": "기준 중위소득 비율 등"},
        Hardness.HARD, 10,
        "{basis} 기준 {max_krw}원 이하 요건입니다. 월 소득인정액을 알려 주시면 "
        "환산해 판정을 마칩니다.",
        _income_threshold_krw,
    ),
    PredicateSpec(
        "enrollment_in", "재학 상태", {"allowed": "허용 상태 목록"},
        Hardness.HARD, 50,
        "요건이 재학 상태({allowed})를 제한합니다. 다음 학기 상태를 알려 주세요.",
        _enrollment_in,
    ),
    PredicateSpec(
        "academic_year_in", "학년", {"allowed": "허용 학년 목록"},
        Hardness.HARD, 55,
        "{allowed}학년만 지원 가능한 공고입니다. 학년을 확인해 주세요.",
        _academic_year_in,
    ),
    PredicateSpec(
        "academic_year_min", "최소 학년", {"min": "정수"},
        Hardness.HARD, 56,
        "{min}학년 이상 요건입니다. 현재 학년을 확인해 주세요.",
        _academic_year_min,
    ),
    PredicateSpec(
        "credits_min", "최소 이수 학점", {"min": "숫자"},
        Hardness.HARD, 40,
        "이수 학점 {min}학점 이상 요건입니다. 현재 이수 학점을 알려 주세요.",
        _credits_min,
    ),
    PredicateSpec(
        "english_test_min", "어학 점수", {"test": "TOEIC 등", "min": "점수"},
        Hardness.HARD, 25,
        "{test} {min}점 이상 요건입니다. 보유 점수나 환산 기준을 알려 주세요.",
        _english_test_min,
    ),
    PredicateSpec(
        "age_max", "연령 상한", {"max": "만 나이"},
        Hardness.HARD, 45,
        "만 {max}세 이하 요건입니다. 생년월일을 확인해 주세요.",
        _age_max,
    ),
    PredicateSpec(
        "age_min", "연령 하한", {"min": "만 나이"},
        Hardness.HARD, 46,
        "만 {min}세 이상 요건입니다. 생년월일을 확인해 주세요.",
        _age_min,
    ),
    PredicateSpec(
        "degree_level_in", "학위 과정", {"allowed": "허용 학위 목록"},
        Hardness.HARD, 48,
        "지원 가능 학위가 {allowed}로 제한됩니다.",
        _degree_level_in,
    ),
    PredicateSpec(
        "household_head", "세대주 요건", {"require": "true/false"},
        Hardness.HARD, 35,
        "세대주 요건이 있습니다. 세대주 여부를 알려 주세요.",
        _household_head,
    ),
    PredicateSpec(
        "home_owned", "무주택 요건", {},
        Hardness.HARD, 34,
        "무주택 요건이 있습니다. 주택 소유 여부를 알려 주세요.",
        _home_owned,
    ),
    PredicateSpec(
        "region_in", "지역", {"allowed": "허용 지역 목록"},
        Hardness.SOFT, 70,
        "활동 지역이 {allowed}입니다. 이동 가능 여부를 알려 주세요.",
        _region_in,
    ),
    PredicateSpec(
        "commute_max_minutes", "통근 시간", {"max": "분"},
        Hardness.SOFT, 65,
        "통근 {max}분 이내 요건입니다. 기준 지역을 알려 주세요.",
        _commute_max_minutes,
    ),
    PredicateSpec(
        "schedule_free", "일정 충돌", {"start": "ISO 시각", "end": "ISO 시각"},
        Hardness.SOFT, 66,
        "행사 일정이 고정 일정과 겹칩니다. 조정 가능한지 알려 주세요.",
        _schedule_free,
    ),
    PredicateSpec(
        "not_already_submitted", "중복 제출 아님", {},
        Hardness.HARD, 5,
        "이미 제출한 이력이 있는지 확인해 주세요.",
        _not_already_submitted,
    ),
    PredicateSpec(
        "major_related", "전공 관련", {"allowed_keywords": "키워드 목록"},
        Hardness.SOFT, 75,
        "전공 관련 요건입니다. 관련성을 확인해 주세요.",
        _major_related,
    ),
    PredicateSpec(
        "docs_required", "제출서류", {"docs": "서류 목록"},
        Hardness.SOFT, 90,
        "제출서류를 확인해 주세요.",
        _docs_required,
    ),
)

REGISTRY: dict[str, PredicateSpec] = {spec.name: spec for spec in SPECS}

EXAM_CODES = {
    "written_exam": "필답고사",
    "english_only": "영어 성적 100%",
    "document": "서류평가",
    "interview": "면접",
    "portfolio": "포트폴리오",
    "practical": "실기",
    "essay": "논술",
}
ENROLLMENT_STATES = {"재학", "휴학", "졸업", "수료", "재학생", "휴학생", "졸업생", "수료생"}
DEGREE_LEVELS = {"학사", "석사", "박사", "전문학사"}
ENGLISH_TESTS = {"TOEIC", "TOEFL", "TEPS", "IELTS", "TOEIC SPEAKING", "OPIC", "G-TELP"}


def _num(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        cleaned = value.replace(",", "").replace("점", "").replace("원", "").strip()
        try:
            return float(cleaned)
        except ValueError:
            return None
    return None


def _as_list(value: Any) -> list[Any] | None:
    if isinstance(value, list):
        return value
    if isinstance(value, (str, int, float)):
        return [value]
    return None


def validate_args(predicate: str, args: dict[str, Any]) -> dict[str, Any] | None:
    """술어 인자를 검사하고 정규화한다. 판정기가 int()에서 터지지 않게 하는 방어선.

    검사를 통과하지 못한 요건은 저장하지 않는다. 잘못된 인자로 판정을 흔드는 것보다
    그 요건을 빼고 undetermined로 두는 편이 정직하다.
    """
    args = dict(args or {})
    if predicate == "gpa_min":
        minimum = _num(args.get("min"))
        if minimum is None:
            return None
        scale = str(args.get("scale", "4.5")).replace("만점", "").strip()
        if scale not in {"4.5", "4.3", "4.0", "100"}:
            scale = "100" if minimum > 5 else "4.5"
        return {"min": minimum, "scale": scale}
    if predicate == "credits_min":
        minimum = _num(args.get("min"))
        if minimum is None or not 1 <= minimum <= 200:
            return None
        return {"min": minimum}
    if predicate == "english_test_min":
        test = str(args.get("test", "")).upper().replace(" ", " ").strip()
        minimum = _num(args.get("min"))
        if test not in ENGLISH_TESTS or minimum is None:
            return None
        return {"test": test, "min": minimum}
    if predicate == "income_bracket_max":
        limit = _num(args.get("max_bracket", args.get("max")))
        if limit is None or not 1 <= limit <= 10:
            return None
        return {"max_bracket": int(limit)}
    if predicate == "income_threshold_krw":
        limit = _num(args.get("max_krw", args.get("max")))
        if limit is None or limit < 100000:
            return None
        out = {"max_krw": int(limit)}
        basis = args.get("basis")
        if isinstance(basis, str) and basis.strip():
            out["basis"] = basis.strip()
        return out
    if predicate in {"age_min", "age_max"}:
        key = "min" if predicate == "age_min" else "max"
        limit = _num(args.get(key, args.get("age")))
        if limit is None or not 14 <= limit <= 80:
            return None
        return {key: int(limit)}
    if predicate == "academic_year_in":
        raw = _as_list(args.get("allowed"))
        if raw is None:
            return None
        years = [_num(y) for y in raw]
        if any(y is None or not 1 <= y <= 6 for y in years):
            return None
        return {"allowed": sorted({int(y) for y in years})}
    if predicate == "academic_year_min":
        minimum = _num(args.get("min", args.get("academic_year")))
        if minimum is None or not 1 <= minimum <= 6:
            return None
        return {"min": int(minimum)}
    if predicate == "enrollment_in":
        raw = _as_list(args.get("allowed"))
        if not raw:
            return None
        states = [str(s).strip() for s in raw if str(s).strip() in ENROLLMENT_STATES]
        if not states:
            return None
        return {"allowed": sorted({s.rstrip("생") if s.endswith("생") else s for s in states})}
    if predicate == "degree_level_in":
        raw = _as_list(args.get("allowed"))
        if not raw:
            return None
        levels = [str(s).strip() for s in raw if str(s).strip() in DEGREE_LEVELS]
        return {"allowed": sorted(set(levels))} if levels else None
    if predicate == "exam_type_not_in":
        raw = _as_list(args.get("types"))
        if not raw:
            return None
        types = [str(t).strip().lower() for t in raw]
        types = [t for t in types if t in EXAM_CODES]
        return {"types": sorted(set(types))} if types else None
    if predicate == "household_head":
        require = args.get("require", True)
        return {"require": bool(require)}
    if predicate == "home_owned":
        return {}
    if predicate == "not_already_submitted":
        return {}
    if predicate == "region_in":
        raw = _as_list(args.get("allowed"))
        if not raw:
            return None
        regions = [str(r).strip() for r in raw if str(r).strip()]
        return {"allowed": regions} if regions else None
    if predicate == "commute_max_minutes":
        limit = _num(args.get("max"))
        return None if limit is None else {"max": int(limit)}
    if predicate == "schedule_free":
        start, end = args.get("start"), args.get("end")
        if not start or not end:
            return None
        try:
            datetime.fromisoformat(str(start))
            datetime.fromisoformat(str(end))
        except ValueError:
            return None
        return {"start": str(start), "end": str(end)}
    if predicate == "major_related":
        raw = _as_list(args.get("allowed_keywords"))
        if not raw:
            return None
        return {"allowed_keywords": [str(k).strip() for k in raw if str(k).strip()]}
    if predicate == "docs_required":
        raw = _as_list(args.get("docs"))
        if not raw:
            return None
        return {"docs": [str(d).strip() for d in raw if str(d).strip()]}
    if predicate == "deadline_after":
        return {}
    return dict(args)

#: 추출 프롬프트에 그대로 넣는 술어 목록. args 스키마까지 프롬프트가 결정한다.
CATALOG: list[dict[str, Any]] = [
    {
        "predicate": spec.name,
        "label": spec.label,
        "args": spec.args,
        "hardness": spec.default_hardness.value,
    }
    for spec in SPECS
    if spec.name != "deadline_after"  # 마감은 공고 메타데이터에서 직접 읽는다
]


def evaluate_predicate(
    requirement: Requirement,
    profile: Profile,
    ctx: EvalContext,
) -> Outcome:
    spec = REGISTRY.get(requirement.predicate)
    if spec is None:
        return Outcome(Tri.UNKNOWN, f"등록되지 않은 술어 '{requirement.predicate}'", {})
    try:
        return spec.fn(profile, dict(requirement.args), ctx)
    except Exception as exc:  # 술어 버그가 판정 전체를 삼키지 않게 한다
        return Outcome(Tri.UNKNOWN, f"술어 실행 오류: {type(exc).__name__}: {exc}", {})
