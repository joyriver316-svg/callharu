---
artifact_contract: "ce-handoff/v1"
created_at: "2026-12-11T08:50:07.6060438Z"
title: "DP Call 월요일 재개 메모"
summary: "외장하드에서 데모를 시작하고 미용실 예약과 NOL 약관의 실제 마이크 성능을 이어서 확인하는 방법"
keywords: ["DP Call", "외장하드", "미용실 예약", "NOL 약관", "Zipformer"]
cwd: "F:/60_ServiceDev/02_Codex/05_callbot_test"
resume_focus: "회사 PC에서 로컬 실행을 확인하고 같은 마이크 문장으로 인식과 재생 시간을 비교"
---

# DP Call 월요일 재개 메모

## 회사 PC에서 열기

1. 외장하드 T7을 연결하고 `60_ServiceDev/02_Codex/05_callbot_test` 폴더를 엽니다. 회사 PC에서는 드라이브 문자가 달라질 수 있습니다.
2. Python 3.11이 설치된 Windows에서 [scripts\start-demo.cmd](../scripts/start-demo.cmd)를 실행합니다. 준비되면 [DP Call 데모](http://127.0.0.1:8000/) 또는 [NOL 약관 상담](http://127.0.0.1:8000/?topic=travel)을 엽니다.
3. 가상환경의 실행 파일이 열리지 않으면 프로젝트 폴더의 PowerShell에서 아래 명령으로 회사 PC의 Python 3.11에 연결하고 필요한 패키지를 확인합니다.

```powershell
py -3.11 -m venv --upgrade .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

모델은 외장하드의 `.models`에 있습니다. 모델·패키지가 로컬에서 사용 가능하고 시작 스크립트의 초기 확인에 네트워크가 필요할 경우, 다음 명령으로 바로 시작할 수 있습니다.

```powershell
.\.venv\Scripts\python.exe -B -m uvicorn labs.app:app --host 127.0.0.1 --port 8000
```

문서 선택, 음색, 속도, 시간 기록 설정은 브라우저에 저장됩니다. 회사 PC에서는 설정을 다시 확인합니다. [README](README.md)에 상세 설치와 테스트 방법이 있습니다.

## 현재 상태

- DP Call의 미용실·약관 모드와 설정 기능을 적용했습니다. PDF 등록·선택, 문서별 사전 편집, 음색·속도 선택이 가능합니다.
- 미용실은 “다음 날로”를 방금 제안한 날짜 기준으로 처리합니다. 합성 음성으로 13일 오후 1시 제안에서 14일 오후 1시로 바꾼 뒤 최종 확인한 예약 한 건만 저장되는 것을 확인했습니다.
- 약관 탭은 선택한 PDF의 근거를 표시합니다. 검증용 PDF 두 건으로 답변과 근거 페이지 분리를 확인했습니다.
- 현재 PC에서 자동 테스트 55개가 통과했습니다. 회사 PC에서는 아직 실행하지 않았습니다.

## 보관 위치

| 경로 | 내용 |
|---|---|
| [data/NOL_국내여행약관.pdf](data/NOL_국내여행약관.pdf) | 기본 등록 약관 |
| [data/documents](data/documents/) | PDF 업로드와 문서별 사전 저장 위치 |
| [data/bookings.sqlite](data/bookings.sqlite) | 미용실 테스트 예약 |
| [data/mic-latency.jsonl](data/mic-latency.jsonl) | 실제 마이크 인식과 재생 지연 |
| [data/server-events.jsonl](data/server-events.jsonl) | 설정 화면의 서버 준비·오류 기록 |
| [data/server-log-archive](data/server-log-archive/) | 보관한 실행 로그 |
| [reference_voice.mp3](reference_voice.mp3) | 참조 목소리 |
| [data/policy-voice-final-comparison.jsonl](data/policy-voice-final-comparison.jsonl) | 합성 음성 비교 기록. 실제 마이크 재생 시간과 별도로 해석 |

## 남은 확인

**설정 → 로그 → 새 음성 상담 시간 기록**을 켜고 새 통화를 시작하면 상담 종류별로 기록이 남습니다. NOL 재측정의 기준 문장은 “여행 잔금은 언제까지 내면 돼요?”와 “지금 폭설이 오는데 여행 출발은 어떻게 돼요?”입니다.

기존 실제 마이크 결과는 각각 **5.21초**, **7.92초**였고 두 발화 모두 Whisper를 실행했습니다. 전체 발화를 Zipformer로 재인식하는 개선은 합성 음성에서 확인했습니다. 이후 마이크 통화에서는 지급 처리와 취소 환급을 묻는 다른 문장이 들어왔으므로 동일 문장 비교는 남아 있습니다.