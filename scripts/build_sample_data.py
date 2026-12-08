"""예제 데이터 생성.

모든 공고문은 실제 모집요강의 형식을 본떠 새로 쓴 합성 표본이다. 실제 기관의
공고가 아니며, 날짜와 수치는 데모 기준으로 조정했다. 프로필 값도 합성값이다.

실행: python scripts/build_sample_data.py
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 8, 9, 0, tzinfo=KST)


def dt(text: str) -> str:
    return datetime.fromisoformat(text).astimezone(timezone.utc).isoformat()


POSTINGS = [
    {
        "posting_id": "TR-EWHA-2027",
        "title": "2027학년도 이화여자대학교 일반편입학 모집요강(요약)",
        "source_url": "https://admission.ewha.ac.kr/sample/2027-transfer",
        "retrieved_at": dt("2026-12-08T07:30:00+09:00"),
        "category": "transfer",
        "deadline": dt("2027-01-06T18:00:00+09:00"),
        "region": "서울",
        "host": "이화여자대학교",
        "text": """2027학년도 이화여자대학교 일반편입학 모집요강(요약)

1. 모집단위: 자연과학대학 수학과, 일반편입 3학년 2명
2. 지원 자격
국내외 4년제 정규대학에서 2학년 이상 수료(예정)하고 평점평균 70점 이상을 취득한 자
전문대학 졸업자로서 전공 심화과정을 이수한 자
3. 전형 방법
필답고사 100%. 전공 수학 20문항, 시험시간 90분.
4. 제출서류
성적증명서 1부, 재학(수료)증명서 1부, 편입학 원서 1부, 자기소개서 1부
5. 원서접수: 2027년 1월 4일 10:00 ~ 1월 6일 18:00, 인터넷 접수만 가능
6. 필답고사: 2027년 1월 16일 10:00, 이화여자대학교 본관
7. 합격자 발표: 2027년 1월 29일
""",
    },
    {
        "posting_id": "TR-KONKUK-2027",
        "title": "2027학년도 건국대학교 일반편입학 전형 안내",
        "source_url": "https://enter.konkuk.ac.kr/sample/2027-transfer",
        "retrieved_at": dt("2026-12-08T07:40:00+09:00"),
        "category": "transfer",
        "deadline": dt("2027-01-07T17:00:00+09:00"),
        "region": "서울",
        "host": "건국대학교",
        "text": """2027학년도 건국대학교 일반편입학 전형 안내

1. 모집단위: 이과대학 물리학과 3학년 편입
2. 지원 자격: 4년제 대학에서 2학년 이상 수료한 자로서 평점평균 3.0/4.5 이상인 자
3. 어학 요건: 공인영어성적 TOEIC 700점 이상, 2025년 1월 1일 이후 취득한 성적에 한함
4. 전형 방법: 1단계 서류평가 100%, 2단계 면접 20%
5. 제출서류: 성적증명서, 재학증명서, 자기소개서, 어학성적표
6. 원서접수: 2027년 1월 5일 10:00 ~ 1월 7일 17:00
7. 면접: 2027년 1월 20일
""",
    },
    {
        "posting_id": "TR-SOGANG-2027",
        "title": "2027학년도 서강대학교 일반편입학 전형 안내",
        "source_url": "https://admission.sogang.ac.kr/sample/2027-transfer",
        "retrieved_at": dt("2026-12-08T07:50:00+09:00"),
        "category": "transfer",
        "deadline": dt("2027-01-02T17:00:00+09:00"),
        "region": "서울",
        "host": "서강대학교",
        "text": """2027학년도 서강대학교 일반편입학 전형 안내

1. 모집단위: 자연과학부 물리학 전공 3학년
2. 전형 방법: 공인영어성적 100% 반영, TOEIC 800점 이상 또는 이에 준하는 환산 점수
3. 지원 자격: 4년제 대학에서 2학년 이상 수료한 자
4. 제출서류: 성적증명서, 재학증명서, 공인영어성적표
5. 원서접수: 2026년 12월 28일 10:00 ~ 2027년 1월 2일 17:00
""",
    },
    {
        "posting_id": "TR-DANKOOK-2027",
        "title": "2027학년도 단국대학교 일반편입학 모집요강(죽전)",
        "source_url": "https://ipsi.dankook.ac.kr/sample/2027-transfer",
        "retrieved_at": dt("2026-12-08T07:55:00+09:00"),
        "category": "transfer",
        "deadline": dt("2027-01-09T18:00:00+09:00"),
        "region": "경기",
        "host": "단국대학교",
        "text": """2027학년도 단국대학교 일반편입학 모집요강(죽전)

1. 모집단위: 통계데이터사이언스학과 3학년
2. 지원 자격: 4년제 대학에서 2학년 이상 수료한 자로서 평점평균 3.0/4.5 이상
3. 어학 요건: TOEIC 750점 이상 또는 TEPS 300점 이상
4. 전형 방법: 서류 60%, 전공필기 40%
5. 제출서류: 성적증명서, 재학증명서, 어학성적표
6. 원서접수: 2027년 1월 6일 10:00 ~ 1월 9일 18:00
""",
    },
    {
        "posting_id": "HS-LH-2027",
        "title": "2027년 상반기 LH 청년 매입임대주택 입주자 모집공고",
        "source_url": "https://apply.lh.or.kr/sample/2027-youth",
        "retrieved_at": dt("2026-12-08T08:00:00+09:00"),
        "category": "housing",
        "deadline": dt("2027-01-16T17:00:00+09:00"),
        "region": "서울",
        "host": "한국토지주택공사",
        "text": """2027년 상반기 LH 청년 매입임대주택 입주자 모집공고

1. 공급 지역: 서울 강남권역, 경기 남부권역
2. 신청 자격
무주택 세대구성원으로서 만 19세 이상 39세 이하인 자
3. 소득 기준: 1인 가구 기준 월평균소득 3,864,000원 이하
4. 자산 기준: 총자산 2억 5,300만원 이하, 자동차 3,800만원 이하
5. 임대 조건: 보증금 100만원, 월 임대료 12만원 수준
6. 신청 기간: 2027년 1월 12일 10:00 ~ 1월 16일 17:00
7. 제출서류: 신청서, 개인정보동의서, 소득증빙서류, 주민등록등본
""",
    },
    {
        "posting_id": "HS-SH-2027",
        "title": "2027년 청년안심주택(역세권 청년주택) 입주자 모집공고",
        "source_url": "https://housing.seoul.go.kr/sample/2027-youth",
        "retrieved_at": dt("2026-12-08T08:05:00+09:00"),
        "category": "housing",
        "deadline": dt("2027-02-03T18:00:00+09:00"),
        "region": "서울",
        "host": "서울주택도시공사",
        "text": """2027년 청년안심주택(역세권 청년주택) 입주자 모집공고

1. 위치: 서울 동작구 사당동 일대
2. 신청 자격: 무주택 세대주, 만 19세 이상 39세 이하, 소득 5구간 이하
3. 소득 기준: 전년도 도시근로자 가구원수별 가구당 월평균소득 120% 이하
4. 임대 조건: 보증금 500만원, 월세 45만원
5. 모집 기간: 2027년 1월 20일 10:00 ~ 2월 3일 18:00
6. 제출서류: 신청서, 주민등록등본, 소득증빙서류
""",
    },
    {
        "posting_id": "CT-DACON-2026",
        "title": "2026 데이콘 월간 해커톤: 생성형 AI 활용 서비스 아이디어",
        "source_url": "https://dacon.io/sample/monthly-2026",
        "retrieved_at": dt("2026-12-08T08:10:00+09:00"),
        "category": "contest",
        "deadline": dt("2026-12-20T23:59:00+09:00"),
        "region": "온라인",
        "host": "데이콘",
        "text": """2026 데이콘 월간 해커톤: 생성형 AI 활용 서비스 아이디어

1. 주제: 생성형 AI로 해결하는 생활 문제
2. 참가 자격: 만 19세 이상 개인 또는 4인 이하 팀
3. 제출물: 아이디어 기획서 5페이지 이내
4. 마감: 2026년 12월 20일 23시 59분
5. 시상: 대상 300만원, 최우수상 100만원
""",
    },
    {
        "posting_id": "CT-PUBLICDATA-2027",
        "title": "2027 공공데이터·AI 활용 아이디어 공모전",
        "source_url": "https://www.data.go.kr/sample/contest-2027",
        "retrieved_at": dt("2026-12-08T08:15:00+09:00"),
        "category": "contest",
        "deadline": dt("2027-01-08T18:00:00+09:00"),
        "region": "온라인",
        "host": "한국지능정보사회진흥원",
        "text": """2027 공공데이터·AI 활용 아이디어 공모전

1. 주제: 공공데이터를 활용한 행정 서비스 개선 아이디어
2. 참가 자격: 만 19세 이상 대한민국 국민, 개인 또는 3인 이하 팀
3. 제출물: 아이디어 기획서 A4 5장 이내, 데이터 활용 계획서, 참가 서약서
4. 제출 방법: 공모전 운영사무국 이메일 접수
5. 접수 기간: 2026년 12월 15일 ~ 2027년 1월 8일 18:00
6. 심사: 서면 80%, 발표 20%
7. 시상: 대상 500만원, 우수상 200만원
""",
    },
    {
        "posting_id": "CT-AI-VOUCHER-2027",
        "title": "2027년 AI 바우처 지원사업 아이디어 공모전",
        "source_url": "https://www.nipa.kr/sample/voucher-2027",
        "retrieved_at": dt("2026-12-08T08:20:00+09:00"),
        "category": "contest",
        "deadline": dt("2027-01-22T17:00:00+09:00"),
        "region": "온라인",
        "host": "정보통신산업진흥원",
        "text": """2027년 AI 바우처 지원사업 아이디어 공모전

1. 주제: 소상공인의 AI 도입을 돕는 서비스 아이디어
2. 참가 자격: 만 19세 이상 개인 또는 5인 이하 팀
3. 제출물: 사업계획서 10장, 예산계획서
4. 접수 기간: 2026년 12월 20일 10:00 ~ 2027년 1월 22일 17:00
5. 시상: 최우수상 300만원
""",
    },
    {
        "posting_id": "SC-YU-2027",
        "title": "2027학년도 1학기 교내 성적우수 장학금 안내",
        "source_url": "https://www.yongin.ac.kr/sample/scholarship-2027",
        "retrieved_at": dt("2026-12-08T08:25:00+09:00"),
        "category": "scholarship",
        "deadline": dt("2027-01-15T18:00:00+09:00"),
        "region": "경기",
        "host": "용인대학교",
        "text": """2027학년도 1학기 교내 성적우수 장학금 안내

1. 대상: 직전 학기 평점평균 3.5/4.5 이상인 재학생
2. 소득 요건: 한국장학재단 소득구분 5구간 이하
3. 제출서류: 장학금 신청서, 성적증명서, 소득구분 확인서
4. 신청 기간: 2027년 1월 11일 09:00 ~ 1월 15일 18:00
5. 지급 금액: 등록금의 30%
""",
    },
]

REVISION_PUBLICDATA = {
    "posting_id": "CT-PUBLICDATA-2027",
    "title": "2027 공공데이터·AI 활용 아이디어 공모전 (접수 기간 연장)",
    "source_url": "https://www.data.go.kr/sample/contest-2027",
    "retrieved_at": dt("2026-12-11T09:00:00+09:00"),
    "category": "contest",
    "deadline": dt("2027-01-15T18:00:00+09:00"),
    "region": "온라인",
    "host": "한국지능정보사회진흥원",
    "revision": 2,
    "text": """2027 공공데이터·AI 활용 아이디어 공모전

1. 주제: 공공데이터를 활용한 행정 서비스 개선 아이디어
2. 참가 자격: 만 19세 이상 대한민국 국민, 개인 또는 3인 이하 팀
3. 제출물: 아이디어 기획서 A4 5장 이내, 데이터 활용 계획서, 참가 서약서, AI 활용 기술설명서 1부
4. 제출 방법: 공모전 운영사무국 이메일 접수
5. 접수 기간: 2026년 12월 15일 ~ 2027년 1월 15일 18:00 (연장)
6. 심사: 서면 80%, 발표 20%
7. 시상: 대상 500만원, 우수상 200만원
""",
}

REVISION_EWHA = {
    "posting_id": "TR-EWHA-2027",
    "title": "2027학년도 이화여자대학교 일반편입학 모집요강(요약, 접수 연장)",
    "source_url": "https://admission.ewha.ac.kr/sample/2027-transfer",
    "retrieved_at": dt("2026-12-11T09:00:00+09:00"),
    "category": "transfer",
    "deadline": dt("2027-01-13T18:00:00+09:00"),
    "region": "서울",
    "host": "이화여자대학교",
    "revision": 2,
    "text": """2027학년도 이화여자대학교 일반편입학 모집요강(요약, 접수 연장)

1. 모집단위: 자연과학대학 수학과, 일반편입 3학년 2명
2. 지원 자격
국내외 4년제 정규대학에서 2학년 이상 수료(예정)하고 평점평균 70점 이상을 취득한 자
전문대학 졸업자로서 전공 심화과정을 이수한 자
3. 전형 방법
필답고사 100%. 전공 수학 20문항, 시험시간 90분.
4. 제출서류
성적증명서 1부, 재학(수료)증명서 1부, 편입학 원서 1부, 자기소개서 1부, 수학과 지원동기 기술서 1부
5. 원서접수: 2027년 1월 4일 10:00 ~ 1월 13일 18:00, 인터넷 접수만 가능
6. 필답고사: 2027년 1월 16일 10:00, 이화여자대학교 본관
7. 합격자 발표: 2027년 1월 29일
""",
}

COMMUTE = {"서울": 55, "경기": 25, "온라인": 0}

BASE_CONSTRAINTS = [
    {"key": "age", "value": 22, "unit": "만 나이", "source": "생년월일", "confidence": 1.0},
    {"key": "birth_date", "value": "2004-08-29", "source": "프로필", "confidence": 1.0},
    {"key": "enrollment", "value": "재학", "source": "재학증명서", "confidence": 1.0},
    {"key": "academic_year", "value": 3, "source": "학적부", "confidence": 1.0},
    {"key": "gpa", "value": {"value": 4.02, "scale": "4.5"}, "source": "성적증명서", "confidence": 1.0},
    {"key": "credits_earned", "value": 68, "source": "성적증명서", "confidence": 1.0},
    {"key": "english_tests", "value": {"TOEIC": 745}, "source": "어학성적표", "confidence": 1.0},
    {"key": "income_bracket", "value": 4, "source": "소득구분 통지", "confidence": 1.0},
    {"key": "degree_level", "value": "학사", "source": "재학증명서", "confidence": 1.0},
    {"key": "major", "value": "빅데이터전공(AI학부)", "source": "학적부", "confidence": 1.0},
    {"key": "nationality", "value": "대한민국", "source": "프로필", "confidence": 1.0},
    {"key": "home_owned", "value": False, "source": "사용자 진술", "confidence": 1.0},
    {"key": "is_household_head", "value": False, "source": "주민등록등본", "confidence": 1.0},
    {
        "key": "documents_ready",
        "value": ["성적증명서", "재학증명서", "주민등록등본"],
        "source": "사용자 확인",
        "confidence": 1.0,
    },
]

SCHEDULE = [
    {"id": "work-mon-am", "start": "2026-12-14T09:00:00+09:00", "end": "2026-12-14T13:00:00+09:00", "kind": "work"},
    {"id": "class-mon-pm", "start": "2026-12-14T15:00:00+09:00", "end": "2026-12-14T18:00:00+09:00", "kind": "class"},
    {"id": "exam-ewha", "start": "2027-01-16T10:00:00+09:00", "end": "2027-01-16T11:30:00+09:00", "kind": "exam"},
]


def profile(user_id: str, label: str, goals: list[str], preferences: list[str], overrides: dict) -> dict:
    constraints = {c["key"]: dict(c) for c in BASE_CONSTRAINTS}
    for key, spec in overrides.items():
        constraints[key] = {**constraints.get(key, {"key": key, "source": "프로필", "confidence": 1.0}), **spec}
    schedule = [
        {**s, "fixed": True} for s in SCHEDULE
    ] if user_id == "user-A" else [
        {**s, "fixed": True} for s in SCHEDULE
    ]
    return {
        "user_id": user_id,
        "label": label,
        "goals": goals,
        "preferences": preferences,
        "constraints": list(constraints.values()),
        "schedule": schedule,
    }


PROFILES = [
    profile(
        "user-A", "편입 목표(기준)", ["편입", "AI 개발 경력"], ["홍보·마케팅 활동 제외", "영어 100% 전형 제외"],
        {
            "excluded_exam_types": {"key": "excluded_exam_types", "value": ["english_only"], "source": "사용자 진술"},
            "region_pref": {"key": "region_pref", "value": ["서울", "경기"], "source": "사용자 진술"},
        },
    ),
    profile(
        "user-C", "같은 사람, 주거 자격값 확인 후", ["편입", "서울 입주"], ["영어 100% 전형 제외"],
        {
            "excluded_exam_types": {"key": "excluded_exam_types", "value": ["english_only"], "source": "사용자 진술"},
            "is_household_head": {"key": "is_household_head", "value": True, "source": "사용자 진술"},
            "income_recognized_krw": {
                "key": "income_recognized_krw",
                "value": 2380000,
                "unit": "원/월",
                "source": "사용자 확인",
            },
            "region_pref": {"key": "region_pref", "value": ["서울", "경기"], "source": "사용자 진술"},
        },
    ),
    profile(
        "user-D", "같은 사람, 목표만 취업으로 변경", ["취업", "포트폴리오"], ["홍보·마케팅 활동 제외", "영어 100% 전형 제외"],
        {
            "excluded_exam_types": {"key": "excluded_exam_types", "value": ["english_only"], "source": "사용자 진술"},
            "region_pref": {"key": "region_pref", "value": ["서울", "경기"], "source": "사용자 진술"},
        },
    ),
]

#: 추출 평가용 정답셋. 각 공고에서 사람이 원문을 읽고 표시한 요건 목록이다.
#: 요건 추출 평가용 정답셋. 공고 원문을 읽고 붙인 요건 목록이다.
GOLD = {
    "TR-EWHA-2027": [
        {
            "predicate": "exam_type_not_in",
            "args": {
                "types": [
                    "written_exam"
                ]
            }
        },
        {
            "predicate": "gpa_min",
            "args": {
                "min": 70,
                "scale": "100"
            }
        },
        {
            "predicate": "docs_required",
            "args": {
                "docs": [
                    "성적증명서 1부",
                    "재학(수료)증명서 1부",
                    "편입학 원서 1부",
                    "자기소개서 1부"
                ]
            }
        }
    ],
    "TR-KONKUK-2027": [
        {
            "predicate": "gpa_min",
            "args": {
                "min": 3.0,
                "scale": "4.5"
            }
        },
        {
            "predicate": "english_test_min",
            "args": {
                "test": "TOEIC",
                "min": 700
            }
        },
        {
            "predicate": "exam_type_not_in",
            "args": {
                "types": [
                    "document",
                    "interview"
                ]
            }
        },
        {
            "predicate": "docs_required",
            "args": {
                "docs": [
                    "성적증명서",
                    "재학증명서",
                    "자기소개서",
                    "어학성적표"
                ]
            }
        }
    ],
    "TR-SOGANG-2027": [
        {
            "predicate": "exam_type_not_in",
            "args": {
                "types": [
                    "english_only"
                ]
            }
        },
        {
            "predicate": "english_test_min",
            "args": {
                "test": "TOEIC",
                "min": 800
            }
        },
        {
            "predicate": "docs_required",
            "args": {
                "docs": [
                    "성적증명서",
                    "재학증명서",
                    "공인영어성적표"
                ]
            }
        }
    ],
    "TR-DANKOOK-2027": [
        {
            "predicate": "gpa_min",
            "args": {
                "min": 3.0,
                "scale": "4.5"
            }
        },
        {
            "predicate": "english_test_min",
            "args": {
                "test": "TOEIC",
                "min": 750
            }
        },
        {
            "predicate": "english_test_min",
            "args": {
                "test": "TEPS",
                "min": 300
            }
        },
        {
            "predicate": "exam_type_not_in",
            "args": {
                "types": [
                    "document",
                    "written_exam"
                ]
            }
        },
        {
            "predicate": "docs_required",
            "args": {
                "docs": [
                    "성적증명서",
                    "재학증명서",
                    "어학성적표"
                ]
            }
        }
    ],
    "HS-LH-2027": [
        {
            "predicate": "home_owned",
            "args": {}
        },
        {
            "predicate": "age_min",
            "args": {
                "min": 19
            }
        },
        {
            "predicate": "age_max",
            "args": {
                "max": 39
            }
        },
        {
            "predicate": "income_threshold_krw",
            "args": {
                "max_krw": 3864000
            }
        },
        {
            "predicate": "region_in",
            "args": {
                "allowed": [
                    "서울 강남권역",
                    "경기 남부권역"
                ]
            }
        },
        {
            "predicate": "docs_required",
            "args": {
                "docs": [
                    "신청서",
                    "개인정보동의서",
                    "소득증빙서류",
                    "주민등록등본"
                ]
            }
        }
    ],
    "HS-SH-2027": [
        {
            "predicate": "household_head",
            "args": {
                "require": True
            }
        },
        {
            "predicate": "age_min",
            "args": {
                "min": 19
            }
        },
        {
            "predicate": "age_max",
            "args": {
                "max": 39
            }
        },
        {
            "predicate": "income_bracket_max",
            "args": {
                "max_bracket": 5
            }
        },
        {
            "predicate": "docs_required",
            "args": {
                "docs": [
                    "신청서",
                    "주민등록등본",
                    "소득증빙서류"
                ]
            }
        }
    ],
    "CT-DACON-2026": [
        {
            "predicate": "age_min",
            "args": {
                "min": 19
            }
        },
        {
            "predicate": "docs_required",
            "args": {
                "docs": [
                    "아이디어 기획서 5페이지 이내"
                ]
            }
        }
    ],
    "CT-PUBLICDATA-2027": [
        {
            "predicate": "age_min",
            "args": {
                "min": 19
            }
        },
        {
            "predicate": "docs_required",
            "args": {
                "docs": [
                    "아이디어 기획서",
                    "데이터 활용 계획서",
                    "참가 서약서"
                ]
            }
        }
    ],
    "CT-AI-VOUCHER-2027": [
        {
            "predicate": "age_min",
            "args": {
                "min": 19
            }
        },
        {
            "predicate": "docs_required",
            "args": {
                "docs": [
                    "사업계획서 10장",
                    "예산계획서"
                ]
            }
        }
    ],
    "SC-YU-2027": [
        {
            "predicate": "gpa_min",
            "args": {
                "min": 3.5,
                "scale": "4.5"
            }
        },
        {
            "predicate": "enrollment_in",
            "args": {
                "allowed": [
                    "재학"
                ]
            }
        },
        {
            "predicate": "income_bracket_max",
            "args": {
                "max_bracket": 5
            }
        },
        {
            "predicate": "docs_required",
            "args": {
                "docs": [
                    "장학금 신청서",
                    "성적증명서",
                    "소득구분 확인서"
                ]
            }
        }
    ]
}

EXPECTED = {
    "TR-EWHA-2027": "eligible",
    "TR-KONKUK-2027": "eligible",
    "TR-SOGANG-2027": "ineligible",
    "TR-DANKOOK-2027": "undetermined",
    "HS-LH-2027": "undetermined",
    "HS-SH-2027": "ineligible",
    "CT-DACON-2026": "eligible",
    "CT-PUBLICDATA-2027": "eligible",
    "CT-AI-VOUCHER-2027": "eligible",
    "SC-YU-2027": "eligible"
}

EVENTS = [
    {
        "event_id": "E01",
        "at": "2026-12-08T09:10:00+09:00",
        "kind": "posting_received",
        "posting_id": "CT-PUBLICDATA-2027",
        "approval": "approve",
        "note": "R1: 신규 통과 → 브리프·서류 목록·일정 초안, 캘린더 승인",
    },
    {
        "event_id": "E02",
        "at": "2026-12-08T09:12:00+09:00",
        "kind": "posting_received",
        "posting_id": "TR-SOGANG-2027",
        "note": "제외 전형(영어 100%) → 판정 ineligible, 알림 없음",
    },
    {
        "event_id": "E03",
        "at": "2026-12-08T09:14:00+09:00",
        "kind": "posting_received",
        "posting_id": "TR-DANKOOK-2027",
        "note": "TOEIC 750 요건 미달 → ineligible, 알림 없음",
    },
    {
        "event_id": "E04",
        "at": "2026-12-08T09:16:00+09:00",
        "kind": "posting_received",
        "posting_id": "HS-LH-2027",
        "note": "R4: 소득 기준이 원 단위 → 판정 불가, 질문 1건",
    },
    {
        "event_id": "E05",
        "at": "2026-12-08T09:18:00+09:00",
        "kind": "posting_received",
        "posting_id": "HS-SH-2027",
        "note": "세대주 요건 미충족 → ineligible, 알림 없음",
    },
    {
        "event_id": "E06",
        "at": "2026-12-08T09:20:00+09:00",
        "kind": "posting_received",
        "posting_id": "CT-DACON-2026",
        "note": "R2: 이미 제출한 공고 재도착 → 침묵, 장부만",
    },
    {
        "event_id": "E07",
        "at": "2026-12-08T09:22:00+09:00",
        "kind": "posting_received",
        "posting_id": "CT-AI-VOUCHER-2027",
        "approval": "reject",
        "note": "R3: 통과했으나 지원서 제출 승인을 사용자가 거절 → 7일 쿨다운",
    },
    {
        "event_id": "E08",
        "at": "2026-12-08T09:24:00+09:00",
        "kind": "posting_received",
        "posting_id": "SC-YU-2027",
        "note": "통과 → 두 번째 알림, 서류 목록만",
    },
    {
        "event_id": "E09",
        "at": "2026-12-08T09:26:00+09:00",
        "kind": "posting_received",
        "posting_id": "TR-EWHA-2027",
        "note": "평점 70/100 요건을 4.5 만점에서 환산해 통과",
    },
    {
        "event_id": "E10",
        "at": "2026-12-08T09:28:00+09:00",
        "kind": "posting_received",
        "posting_id": "TR-KONKUK-2027",
        "note": "통과",
    },
    {
        "event_id": "E11",
        "at": "2026-12-11T09:05:00+09:00",
        "kind": "posting_revised",
        "posting_id": "TR-EWHA-2027",
        "revision": "data/revisions/TR-EWHA-2027.json",
        "note": "R5: 접수 연장 + 서류 추가 → 변경점만 알림",
    },
    {
        "event_id": "E12",
        "at": "2026-12-11T09:10:00+09:00",
        "kind": "user_answer",
        "posting_id": "HS-LH-2027",
        "constraint_key": "income_recognized_krw",
        "value": 2380000,
        "note": "R4 후속: 사용자가 월 소득인정액을 답변 → 재판정",
    },
    {
        "event_id": "E13",
        "at": "2026-12-09T09:00:00+09:00",
        "kind": "posting_received",
        "posting_id": "TR-SOGANG-2027",
        "note": "같은 공고 재수집 → decision_hash 동일 → 알림 없음",
    },
]


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    for sub in ("postings", "revisions", "profile", "events", "labels"):
        (DATA / sub).mkdir(parents=True, exist_ok=True)
    for posting in POSTINGS:
        write_json(DATA / "postings" / f"{posting['posting_id']}.json", posting)
    write_json(DATA / "revisions" / "CT-PUBLICDATA-2027.json", REVISION_PUBLICDATA)
    write_json(DATA / "revisions" / "TR-EWHA-2027.json", REVISION_EWHA)
    for prof in PROFILES:
        write_json(DATA / "profile" / f"{prof['user_id'].lower().replace('user-', '')}.json", prof)
    write_json(
        DATA / "profile" / "commute.json",
        {"unit": "minutes", "from": "기흥구 구갈동", "minutes": COMMUTE},
    )
    with (DATA / "events" / "main.jsonl").open("w", encoding="utf-8") as fh:
        for event in EVENTS:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    write_json(DATA / "labels" / "realistic_gold.json", GOLD)
    write_json(
        DATA / "labels" / "realistic_expected.json",
        {
            "note": "프로필 A(편입 목표, 제외 전형 english_only, 학점 4.05/4.5, TOEIC 735, 소득 4구간, 만 22세, 세대주 아님) 기준 기대 판정.",
            **EXPECTED,
        },
    )
    print(f"postings={len(POSTINGS)} profiles={len(PROFILES)} events={len(EVENTS)}")


if __name__ == "__main__":
    main()
