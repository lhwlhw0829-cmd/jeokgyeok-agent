# 3분 데모 촬영 대본

제출물은 "사용자와 문제 → 정상 작동 → 중복·정정·거절 중 한 장면 → 결과" 순서의 3분 이내 영상이다.
아래 장면은 모두 실제 실행 화면으로 찍을 수 있게 준비되어 있다. 컷 편집은 최소화하고,
재현 검증에서 같은 장면이 다시 나오도록 명령을 그대로 쓴다.

촬영 전 준비

```bash
export PYTHONPATH=src
rm -rf runs/take && python -m jeokgyeok replay --profile a --run-id take --no-agent
```

## 0:00–0:30 사용자와 문제

- 화면: `data/profile/a.json` 일부, `data/postings/` 목록
- 내레이션: "하루에 스무 건 넘는 공고를 훑지만, 자격이 맞는지는 지원 직전에야 확인합니다.
  문제는 알림이 적은 것이 아니라, 자격이 맞지 않는 공고를 걸러 주지 못한다는 점입니다."

## 0:30–1:40 정상 작동

```bash
python -m jeokgyeok replay --profile a --run-id take --skip 0 --limit 1
```

- 화면: `[알림] E01 CT-PUBLICDATA-2027 eligible` 줄, 이어서 에이전트 실행 로그
  (`list_notifications → read_posting → check_eligibility → read_span → draft_brief`),
  승인 게이트(`propose_calendar_block`, `submit_application`)와 승인 이후 실행
- 이어서 브리프를 연다: `runs/take/briefs/CT-PUBLICDATA-2027.md`
- 내레이션: "판정은 모델이 아니라 판정기가 합니다. 같은 입력이면 같은 해시가 나옵니다.
  에이전트는 원문 인용을 확인하고 브리프와 일정 초안을 만들고, 캘린더와 제출은 승인을 받은 뒤에 실행합니다."

## 1:40–2:20 중복 또는 거절 한 장면

중복(침묵):

```bash
python -m jeokgyeok replay --profile a --run-id take --skip 5 --limit 1
```

- 화면: `[침묵] E06 CT-DACON-2026 eligible  이미 제출을 마친 건이다`
- 내레이션: "이미 제출한 공고가 다시 들어와도 말을 걸지 않습니다. 장부에만 남깁니다."

거절(승인 거부):

```bash
python -m jeokgyeok replay --profile a --run-id take --skip 6 --limit 1
```

- 화면: 승인 요청 → 거절 → `reject_until` 기록, 이어지는 요약에서 "재제안하지 않는다"
- 장부 확인: `python -c "import json;print(json.load(open('runs/take/ledger.json'))['entries']['CT-AI-VOUCHER-2027'])"`

## 2:20–2:45 정정

```bash
python -m jeokgyeok replay --profile a --run-id take --skip 10 --limit 1
```

- 화면: `[알림] E11 TR-EWHA-2027  공고 정정 · deadline … → … ; 추가: …`
- 내레이션: "공고가 정정되면 이전 판정과 알림을 무효화하고 바뀐 조항만 보여 줍니다."

## 2:45–3:00 결과

```bash
python -m jeokgyeok eval
```

- 화면: `runs/evaluation.json`의 요약 수치 (알림 정밀도 1.00, 재현 불일치 0)
- 내레이션: "같은 입력으로 두 번 돌려도 판정이 갈리지 않습니다. 재현 검증도 같은 명령으로 확인할 수 있습니다."

## 촬영 시 주의

- 에이전트 단계는 모델 호출이 있어 장면마다 30초 안팎 걸린다. 미리 한 번 돌려 시간을 재 두고,
  필요하면 해당 장면만 다시 찍는다.
- 화면에 개인정보가 보이지 않게 한다. 프로필은 합성값이지만, 브라우저 탭이나 메신저 알림은 끈다.
- 승인·거절 장면은 실제 사람이 화면에서 결정하는 것처럼 찍는다. 이벤트 파일의 `approval` 값은
  데모 재생용이며, 실제 운용에서는 체크포인터에 멈춘 승인 화면에서 사람이 고른다.
