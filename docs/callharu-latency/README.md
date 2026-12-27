# 콜하루 통화 응답 속도 개선: 문서 모음

전화 고객이 말을 끝낸 뒤 AI의 첫 음성이 나올 때까지의 시간을 줄이는 작업의 문서다. 개발은 아직 시작하지 않았다.

## 문서

| 파일 | 내용 | 상태 |
|---|---|---|
| [architecture.md](architecture.md) | 설계 문서. 현재 구조, 목표 구조, 확정된 결정, 개발 순서 | 결정 확인 완료, 외부 검수 전 |
| [gemini-strategy.md](gemini-strategy.md) | 구상의 출발점이 된 Gemini 대화 원문 | 참고용. 명세 아님 |
| [review-request.md](review-request.md) | Codex에 전달할 검수 요청문 | 전달 전 |
| `review-codex.md` | Codex의 검수 결과 | 작성 중 |
| [HANDOFF.md](HANDOFF.md) | 새 대화에서 이어서 할 때 먼저 읽는 인계 문서 | 2026-12-25 기준 |

## 진행 순서

1. Gemini 대화로 구상 — 완료
2. 코드를 읽고 설계 문서 작성, 결정 확인 — 완료
3. Codex가 코드와 대조해 검수 → `review-codex.md` — **다음**
4. 검수 지적을 "반영 / 해당 없음 / 결정 필요"로 분류하고 설계 문서 수정
5. 개발. `architecture.md` 8장의 단계를 하나씩 진행하고, 단계마다 완료 기준을 확인

## 관련 자료

- 자매 저장소 `D:\Projects\answerly\docs`의 GPU·API 추천 문서 세 개. 요지는 `architecture.md` 9.3절에 반영했다.
- 이 폴더 밖의 `docs/` 문서는 이 작업 이전의 것이며 옮기지 않았다.

## 주의

- `gemini-strategy.md`에는 브랜드, 요금제, 영업 전략 논의가 들어 있다. 공개 저장소에 올리기 전에 포함 여부를 정한다.
- 문서의 속도 수치는 대부분 측정 전 어림값이다. 0단계 측정 뒤에 고친다.
