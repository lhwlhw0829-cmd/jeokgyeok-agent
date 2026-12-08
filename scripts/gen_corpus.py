"""합성 코퍼스 생성.

판정기와 정책의 동작을 넓은 조합에서 확인하기 위한 표본 40건을 만든다. 각 공고는
선언된 기대 판정(expected)을 먼저 정하고, 그 판정이 나오도록 요건 문장을 조립한다.
따라서 이 코퍼스는 모델 품질이 아니라 배선과 논리를 검사한다. 실제 공고 문장을 읽고
붙인 정답셋은 data/labels/realistic_gold.json이다.

실행: python scripts/gen_corpus.py
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "corpus" / "synthetic.jsonl"
KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 8, 9, 0, tzinfo=KST)

# 프로필 A의 자격값: 학점 4.02/4.5, TOEIC 745, 소득 4구간, 만 22세, 제외 전형 english_only
COMBOS = [
    # (gpa_min, english, income_max, age_max, exam, deadline_days, expected)
    (3.0, 700, None, 39, "written_exam", 20, "eligible"),
    (4.0, 700, None, 39, "written_exam", 20, "eligible"),
    (4.3, 700, None, 39, "written_exam", 20, "ineligible"),
    (4.0, 745, None, 39, "document", 15, "eligible"),
    (3.5, 800, None, 39, "document", 12, "ineligible"),
    (3.5, 735, None, 39, "english_only", 10, "ineligible"),
    (3.0, None, 3, 39, "document", 8, "ineligible"),
    (3.0, None, 4, 39, "document", 8, "eligible"),
    (3.0, None, 7, 39, "document", 6, "eligible"),
    (3.0, None, None, 21, "document", 9, "ineligible"),
    (3.0, None, None, 22, "document", 9, "eligible"),
    (None, None, None, None, "written_exam", 2, "eligible"),
    (None, None, None, None, "written_exam", -2, "expired"),
    (4.5, 900, None, 39, "interview", 18, "ineligible"),
    (4.4, 735, None, 39, "interview", 18, "ineligible"),
    (4.0, 730, None, 39, "interview", 18, "eligible"),
    (3.8, 735, 5, 35, "written_exam", 25, "eligible"),
    (3.8, 735, 4, 21, "written_exam", 25, "ineligible"),
    (2.9, 600, None, 39, "document", 30, "eligible"),
    (3.2, 705, None, 33, "document", 30, "eligible"),
    (3.2, 705, 2, 33, "document", 30, "ineligible"),
    (4.0, 730, 6, 39, "written_exam", 14, "eligible"),
    (4.0, 730, 6, 39, "english_only", 14, "ineligible"),
    (3.6, 730, 9, 38, "written_exam", 11, "eligible"),
    (3.6, 730, 9, 38, "portfolio", 11, "eligible"),
    (4.0, 735, 4, 22, "interview", 7, "eligible"),
    (4.0, 735, 3, 22, "interview", 7, "ineligible"),
    (3.3, 720, 8, 30, "written_exam", 5, "eligible"),
    (3.3, 720, 8, 29, "written_exam", 5, "eligible"),
    (4.35, 800, 5, 39, "document", 3, "ineligible"),
    (4.0, 700, 5, 39, "document", 3, "eligible"),
    (3.0, 700, None, 39, "email", 40, "eligible"),
    (3.0, 700, None, 39, "written_exam", -1, "expired"),
    (4.5, 800, 2, 25, "interview", 16, "ineligible"),
    (4.0, 735, 4, 24, "interview", 16, "eligible"),
    (3.9, 735, 4, 23, "written_exam", 13, "eligible"),
    (3.9, 735, 4, 22, "written_exam", 13, "eligible"),
    (4.25, 900, 4, 22, "written_exam", 21, "ineligible"),
    (4.0, 700, 4, 22, "written_exam", 21, "eligible"),
    (3.7, 735, 4, 39, "practical", 17, "eligible"),
]

EXAM_LABEL = {
    "written_exam": "필답고사 100%",
    "document": "서류평가 100%",
    "interview": "서류 60%, 면접 40%",
    "english_only": "공인영어성적 100%",
    "portfolio": "포트폴리오 100%",
    "practical": "실기 100%",
    "email": "서류평가 100%",
}


def build(idx: int, combo) -> dict:
    gpa, english, income, age_max, exam, days, expected = combo
    pid = f"SYN-{idx:02d}"
    deadline = NOW + timedelta(days=days)
    clauses: list[str] = []
    reqs: list[dict] = []

    age_clause = f"만 19세 이상 {age_max}세 이하인 자" if age_max else "만 19세 이상인 자"
    clauses.append(age_clause)
    if age_max:
        reqs.append({"predicate": "age_max", "args": {"max": age_max}, "hardness": "hard", "quote": age_clause})
    else:
        reqs.append({"predicate": "age_min", "args": {"min": 19}, "hardness": "hard", "quote": age_clause})

    if gpa:
        gpa_clause = f"평점평균 {gpa}/4.5 이상인 자"
        clauses.append(gpa_clause)
        reqs.append({"predicate": "gpa_min", "args": {"min": gpa, "scale": "4.5"}, "hardness": "hard", "quote": gpa_clause})
    if english:
        eng_clause = f"공인영어성적 TOEIC {english}점 이상"
        clauses.append(eng_clause)
        reqs.append(
            {"predicate": "english_test_min", "args": {"test": "TOEIC", "min": english}, "hardness": "hard", "quote": eng_clause}
        )
    if income:
        inc_clause = f"소득 {income}구간 이하인 자"
        clauses.append(inc_clause)
        reqs.append(
            {"predicate": "income_bracket_max", "args": {"max_bracket": income}, "hardness": "hard", "quote": inc_clause}
        )

    exam_clause = f"전형 방법: {EXAM_LABEL[exam]}"
    clauses.append(exam_clause)
    if exam == "english_only":
        reqs.append(
            {"predicate": "exam_type_not_in", "args": {"types": ["english_only"]}, "hardness": "hard", "quote": exam_clause}
        )
    elif exam == "written_exam":
        reqs.append(
            {"predicate": "exam_type_not_in", "args": {"types": ["written_exam"]}, "hardness": "hard", "quote": exam_clause}
        )

    deadline_text = deadline.strftime("%Y년 %m월 %d일 %H:%M")
    text = (
        f"{pid} 합성 공고: 2027년 청년 지원 사업 {idx}차\n\n"
        f"1. 지원 자격: {' '.join(clauses)}\n"
        f"2. 전형 방법: {EXAM_LABEL[exam]}\n"
        f"3. 접수 기간: {deadline_text}까지\n"
        f"4. 제출서류: 신청서, 개인정보동의서\n"
    )
    doc_clause = "제출서류: 신청서, 개인정보동의서"
    reqs.append({"predicate": "docs_required", "args": {"docs": ["신청서", "개인정보동의서"]}, "hardness": "soft", "quote": doc_clause})

    return {
        "posting_id": pid,
        "title": f"{pid} 합성 공고: 2027년 청년 지원 사업 {idx}차",
        "source_url": f"https://example.org/synthetic/{pid}",
        "retrieved_at": NOW.isoformat(),
        "category": "contest",
        "deadline": deadline.astimezone(timezone.utc).isoformat(),
        "region": "온라인",
        "host": "합성기관",
        "text": text,
        "requirements": reqs,
        "expected": expected,
    }


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    rows = [build(i + 1, combo) for i, combo in enumerate(COMBOS)]
    with OUT.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["expected"]] = counts.get(row["expected"], 0) + 1
    print(f"{len(rows)}건 생성 · {counts}")


if __name__ == "__main__":
    main()
