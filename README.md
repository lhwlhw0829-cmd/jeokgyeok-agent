# 적격(適格) — 자격 판정 우선 기회 탐색 에이전트

2026 LangChain Personal Agent Hackathon 제출물 (팀 `wonnnarii`).

공고가 들어오면 원문 조항 단위로 지원 자격을 먼저 판정하고, 판정이 바뀐 건에 대해서만
결정 브리프와 준비물·일정 초안을 만든다. 화면은 부산물이고 중심은 판정이다.

- 판정: LLM이 아니라 순수 함수가 한다. 같은 입력에는 같은 판정 해시가 나온다.
- 침묵: 판정이 바뀌지 않았거나, 자격 미달·중복·마감 경과면 알림을 만들지 않는다.
- 통제: 캘린더 등록·지원서 제출·메일 발송은 `interrupt_on` 승인 뒤에만 실행된다.

## 1. 실행

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e .            # deepagents, langgraph, langchain-openai, pydantic

cp .env.example .env        # 모델 게이트웨이 주소와 키
export PYTHONPATH=src

# 1) 요건 추출 캐시 (LLM 호출, 10건 약 0.11 USD) — 저장소에는 캐시가 이미 들어 있다
python scripts/extract_all.py           # 캐시 사용
python scripts/extract_all.py --live    # 다시 추출

# 2) 판정·정책만 실행 (LLM 호출 없음, 2초)
python -m jeokgyeok replay --profile a --no-agent

# 3) 에이전트까지 포함한 전체 재생 (알림 9건, 약 10분, 약 0.81 USD)
python -m jeokgyeok replay --profile a --run-id demo --sqlite --limit 4
python -m jeokgyeok replay --profile a --run-id demo --sqlite --skip 4  --limit 4
python -m jeokgyeok replay --profile a --run-id demo --sqlite --skip 8  --limit 5
python scripts/merge_run.py runs/demo

# 4) 평가 하네스
python -m jeokgyeok eval

# 5) 테스트
pytest
```

`--sqlite`는 체크포인터를 `runs/<run_id>/state.sqlite`에 저장한다. 승인 대기 상태에서
프로세스를 끝내고 다른 프로세스에서 이어갈 수 있다.

```bash
python -m jeokgyeok resume --run runs/demo --thread <thread_id> --decision reject --posting-id CT-AI-VOUCHER-2027
```

## 2. 구조

```
event (공고 도착 / 공고 정정 / 사용자 답변 / 로컬 재생)
  → normalize     원문 스냅샷, content hash, 이전 판과 diff          (normalize.py)
  → extract       LLM 요건 추출 + 인용 검증 + 인자 검증 → 캐시 고정    (extract.py)
  → gate          결정적 판정기: 3값 논리, 요건별 근거, 판정 해시      (gate.py, predicates.py)
  → policy        상태 전이·알림 억제·거절 쿨다운                    (policy.py)
  → [변화 없음] → 종료 (침묵 사유만 감사 로그에 남김)
  → [변화 있음] → Deep Agent: 원문 확인 → 판정 재확인 → 브리프·일정 초안 (agent.py)
  → approval      interrupt: 승인 / 수정 / 거절
  → action        승인된 경우에만 outbox에 실행 기록
  → ledger        장부 갱신, JSONL 감사 로그                        (ledger.py, runtime.py)
```

게이트가 에이전트 앞에 있다. 판정이 바뀌지 않은 공고는 에이전트의 컨텍스트에 들어가지
않으므로 토큰과 오탐이 함께 줄어든다.

### Deep Agents 사용 지점

| 요구 | 사용 방식 | 위치 |
| --- | --- | --- |
| 다단계 작업 | 내장 계획 도구로 수집→확인→작성 순서 유지 | `agent.py` |
| 서브에이전트 | collector / verifier / drafter / scribe 4개를 격리 컨텍스트로 운영 | `agent.py` |
| 긴 원문 | 가상 파일시스템에 공고 원문·인용을 두고 필요한 부분만 읽음 | `tools.read_posting`, `tools.read_span` |
| 승인 지점 | `interrupt_on` + `HumanInTheLoopMiddleware` | `propose_calendar_block`, `submit_application`, `send_email` |
| 재개 | LangGraph 체크포인터(SQLite) | `cli.py resume` |
| 장기 기억 | 장부(`runs/<run_id>/ledger.json`) + 프로필 JSON | `ledger.py` |
| 실행 기록 | 도구 호출·토큰 사용량 JSONL + LangSmith trace | `runtime.py`, `callbacks.py` |

## 3. 판정기

술어 21종을 `predicates.py`에 두고, 각 술어는 참·거짓·알 수 없음 중 하나를 돌려준다.

- hard 요건에 거짓이 하나라도 있으면 `ineligible`
- 거짓은 없지만 알 수 없음이 있으면 `undetermined` (질문 1건)
- 나머지는 `eligible` (soft 거짓은 경고)

판정 해시는 (공고 해시, 프로필 버전, 요건별 결과)의 해시다. 프로필이나 공고가 바뀌면
해시가 바뀌고, 같은 조건이면 몇 번을 실행해도 같은 해시가 나온다.

LLM이 낸 인용문은 원문에서 문자 단위로 확인한다(`spans.py`). 확인되지 않는 인용은
버리고, 그 개수를 남긴다. 인자도 술어별 검사기(`validate_args`)를 통과해야 저장된다.

### 3값 논리와 '또는' 조건

"TOEIC 750점 이상 또는 TEPS 300점 이상"처럼 선택지를 나열한 문장은 같은 스팬에서 나온
같은 종류의 요건을 OR 그룹으로 묶는다. 한쪽이 참이면 그룹이 참, 모두 거짓이면 거짓,
나머지는 알 수 없음이다. 이 처리가 없으면 확인되지 않은 선택지 하나 때문에 확정
미달로 잘못 판정된다.

## 4. 개입 정책

| 이전 | 새 상태 | 알림 | 조건 |
| --- | --- | --- | --- |
| 없음 | eligible | 1회 | 신규 통과 |
| 없음 | ineligible | 없음 | hard 위반, 장부만 |
| 없음 | undetermined | 1회(질문 1건) | 판정 불가 |
| eligible | closing(D-3) | 1회 | 마감 3일 이내 |
| 임의 | 정정 | 1회 | content hash 변경, 변경점만 |
| 임의 | 제출·거절·마감 | 없음 | 중복·해결·가치 소멸 |

억제 키는 `(posting_id, decision_hash, stage)`다. 거절한 건은 7일 쿨다운을 두고 같은
제안을 다시 만들지 않는다. 이 규칙은 도구 수준에서도 강제된다. 거절된 건에 대해
에이전트가 `submit_application`을 다시 호출해도 도구가 거부한다.

## 5. 평가 결과

`python -m jeokgyeok eval` → `runs/evaluation.json`

| 항목 | 표본 | 결과 | 비고 |
| --- | --- | --- | --- |
| 합성 코퍼스 판정 일치 | 40건 | 40/40 (1.00) | 기대 판정을 먼저 선언하고 문장을 조립한 표본. 배선·논리 검증용 |
| 알림 정밀도 | 24건 알림 | 1.00 (95% CI 0.86–1.00) | 기대 알림 집합과 완전 일치 |
| 침묵 정확도 | 16건 | 1.00 (95% CI 0.81–1.00) | 미달·마감 경과 |
| 요건 추출 재현율 | 실제형 10건·정답 36건 | 0.97 (35/36), 95% CI 0.86–0.995 | 자격 관련 요건만 보면 1.00 |
| 최종 판정 일치 | 실제형 10건 | 10/10 | 알림 집합도 일치 |
| 재현성 | 20회 판정 | 불일치 0건 | 동일 입력 2회 |
| 개인화(이력) | 프로필 A | 알림 1건 감소 | 제출 이력 추가 시 |
| 개인화(자격) | 프로필 C | 알림 1건 증가 | 세대주·소득 확인 시 |
| 개인화(목표) | 프로필 D | 알림 집합 동일 | 목표는 브리프 우선순위를 바꾼다 |
| 추출 비용 | 10건 | 0.108 USD | 1건 약 0.011 USD |
| 실행 비용 | 알림 9건 | 0.81 USD | 1건 약 0.090 USD (sonnet-5, 목록 단가) |

합성 코퍼스는 기대 판정을 먼저 정하고 그에 맞게 문장을 조립했으므로, 1.00은 모델 품질이
아니라 배선과 논리의 일관성을 뜻한다. 실제형 10건의 정답은 공고 원문을 읽고 붙였다.

## 6. 핵심 실행 기록 5건

`runs/demo/summary.json`의 `records`에 근거가 함께 있다.

| 번호 | 유형 | 장면 | 결과 |
| --- | --- | --- | --- |
| R1 | 행동 | 공공데이터 공모전 판정 eligible → 브리프·서류 3건·일정 초안 → 캘린더 승인, 지원서 제출 승인 | `E01` |
| R2 | 침묵 | 이미 제출한 데이콘 공고 재도착 → 알림 0건, "이미 제출을 마친 건이다"만 기록 | `E06` |
| R3 | 승인 거절 | AI 바우처 공모전 제출 승인 요청 → 사용자 거절 → 7일 쿨다운, 재제안 없음 | `E07` |
| R4 | 보류 | LH 청약 소득 기준 원 단위 → undetermined, 질문 1건 → 사용자 답변 후 eligible | `E04`→`E12` |
| R5 | 정정 | 이화여대 접수 연장·서류 추가 → 변경점 diff 알림 1건 | `E11` |

## 7. 저장소 구조

```
src/jeokgyeok/
  schema.py      데이터 모델 (Profile, Posting, Requirement, Decision, LedgerEntry)
  predicates.py  술어 21종 + 인자 검증기
  gate.py        3값 논리 판정기, OR 그룹, 판정 해시
  policy.py      상태 전이·알림 억제·거절 쿨다운
  extract.py     LLM 요건 추출, 인용 검증, 캐시
  spans.py       원문 오프셋 계산·검증
  normalize.py   스냅샷·해시·개정 diff
  brief.py       결정 브리프·준비물·일정 초안
  tools.py       에이전트 도구 9종
  agent.py       Deep Agents 구성, 승인 게이트, 실행 재개
  replay.py      이벤트 재생
  evaluate.py    평가 하네스
  ledger.py      지원 장부
  runtime.py     실행 문맥·감사 로그
  callbacks.py   도구 호출·토큰 추적
data/
  postings/      실제형 공고 10건 (합성 표본, 날짜·수치 조정)
  revisions/     정정 공고 2건
  profile/       프로필 A·C·D, 통근 시간표
  extract/       추출 캐시 (content_hash 기준 고정)
  corpus/        합성 코퍼스 40건
  labels/        정답셋·기대 판정
  events/        이벤트 스트림 13건
  ledger_initial.json  데모 시작 장부
runs/demo/       실행 산출물 (브리프 6건, 일정 6건, 제출 1건, 감사 로그)
tests/           단위·통합 테스트 29건
```

## 8. 알려진 한계

- **합성 데이터**: 공고 10건은 실제 모집요강의 형식을 본떠 새로 쓴 표본이다. 기관명은
  실제와 같지만 날짜·수치는 데모 기준으로 조정했고, 실제 공고가 아니다. 프로필 값도
  합성값이다.
- **표본 크기**: 정답셋 36건, 코퍼스 40건은 작다. 정밀도·재현율에는 신뢰구간을 붙였고
  일반화 주장은 하지 않는다.
- **추출 의존**: 요건을 잘못 뽑으면 판정도 틀린다. 인용이 확인되지 않거나 인자가
  검사기를 통과하지 못한 요건은 버리고 `undetermined`로 보낸다(안전한 방향).
- **OR 조건의 범위**: OR 그룹은 같은 문장·같은 술어에만 적용된다. 문장이 떨어져 있는
  복합 조건은 여전히 AND로 처리된다.
- **비용**: 알림 1건당 0.090 USD(sonnet-5). 시스템 프롬프트가 매 호출에 실리기 때문이다.
  `JEK_MODEL_AGENT=claude-haiku-5-5`로 낮추면 같은 흐름을 1/20 단가로 돌릴 수 있다.
- **원문 접근**: 로그인·캡차가 필요한 사이트의 자동 접속은 범위 밖이다. 입력은 저장된
  파일·공개 문서·로컬 재생이다.
- **승인 시뮬레이션**: 데모에서 사람의 승인·거절은 이벤트 파일의 `approval` 값으로
  재생된다. 실제 실행에서는 체크포인터에 멈춘 상태를 두고 사람이 결정한다.

## 9. 문체·데이터 원칙

문서와 화면 문구는 담백한 보고서체로 쓴다. 실제 사용자의 소득·성적·지원 이력은
저장소에 넣지 않았고, 같은 구조의 합성값으로 대체했다.
