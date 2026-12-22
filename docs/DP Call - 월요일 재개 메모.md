---
artifact_contract: "ce-handoff/v1"
created_at: "2026-12-11T08:50:07.6060438Z"
title: "DP Call 월요일 재개 메모"
summary: "이전 로컬 데모의 검증 기록과 현재 서버 전용 포털 실행 안내"
keywords: ["DP Call", "외장하드", "미용실 예약", "NOL 약관", "Zipformer"]
cwd: "F:/60_ServiceDev/02_Codex/Answerly"
resume_focus: "현재 실행 방법은 Answerly-사용방법.txt 참고"
---

# DP Call 월요일 재개 메모

## 현재 실행 방법

[Answerly-start.cmd](../Answerly-start.cmd)를 실행하고 [운영 포털](http://127.0.0.1:8030/app)을 엽니다. [사용 안내](../Answerly-사용방법.txt)에 서버 연결과 종료 방법이 있습니다.

아래 내용은 2026년 12월 11일 로컬 데모의 검증 기록입니다.

## 데모 검증 당시 상태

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