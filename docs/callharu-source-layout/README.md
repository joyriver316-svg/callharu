# Callharu 소스 위치

기존 설계 문서나 작업 기록에 이전 경로가 남아 있을 때 이 표를 기준으로 찾는다.

| 영역 | 현재 위치 |
|---|---|
| 홈페이지 | `home/` |
| 점주 | `app/` 아래 dashboard, stores, customers, bookings, calls, messages, reports, settings, tools |
| 관리자 | `admin/` 아래 accounts, monitoring, policies, models, billing, operations |
| 일반 고객 | `talk/index.html`과 search, stores, chat, voice, calls, bookings, i18n, assets |
| 업무 규칙 | `core/` 아래 stores, search, consultation, bookings, calls, policies, usage |
| 전화 연결 | `phone/` 아래 inbound, outbound, callback, handoff, kat |
| 음성 | `voice/` 아래 stt, tts, vad, streaming, languages, providers |
| 품질관리 | [quality/](../../quality/README.md) 아래 s01~s06과 web |
| 기반 기능 | `shared/` 아래 db, auth, config 및 모델 준비 |
| 외부 API | [api/v1/](../../api/v1/README.md) 경로 예약 |
| 실행과 배포 | service, infra, scripts |
| 실험 및 검증 | labs, measure, tests |
| 문서 및 산출물 | docs, outputs |

## 목업, 브라우저 실험과 운영 도구

| 이전 위치 | 현재 위치 | 용도 |
|---|---|---|
| `mockup/` | `labs/mockup/` | 점주와 관리자의 예시 데이터 기반 화면 |
| `web/`의 실험 화면 | `labs/browser/` | 실험용 브라우저 통화 UI |
| `web/fonts/` | `shared/assets/fonts/` | 공용 글꼴 및 라이선스 |
| `home/`의 브랜드 이미지 | `shared/assets/logos/`, `shared/assets/icons/` | 공용 로고 및 아이콘 |
| `scripts/`의 실행 및 관리 파일 | [scripts/](../../scripts/README.md) 아래 start, deploy, setup, maintenance, diagnostics | 실행과 설치, 배포 및 검증 |

브라우저에서 사용하는 `/portal/font.woff2`, `/fonts/`, `/haru-logo.png`, `/mockup/registration.js` 등 기존 주소는 유지한다.
`quality/web/`은 품질관리 전용 UI로 계속 사용한다.

## 변경할 곳 찾기

- 예전 `mockup/talk.html`은 [talk/index.html](../../talk/index.html)로 옮겼다. 정적 파일의 로드 순서와 개발 배포는 [TALK 명세](../guides/Callharu-TALK.md)를 참고한다.
- 기존 서버는 `service/main.py`로 시작한다. 주소 분기는 `shared/config/hosts.py`에서 처리한다. 점주용 공개 파일 이름과 내부 경로는 `app/assets.py`에서 연결한다.
- 예전 `admin/quality.js`는 운영 통화 검토에 쓰이므로 `admin/monitoring/quality.js`에 있다. 별도 평가 기능은 `quality/`를 사용한다.
- `scripts/quality_*.py`와 `scripts/mic/`의 평가 코드와 화면은 `quality/`로 옮겼다. 기존 8032·8033 실행 스크립트는 유지한다.
- 공통 업무 규칙은 `core/`에서 관리한다. 콜백 요청과 상태 관리는 `core/calls/callback.py`, KAT 발신은 `phone/outbound/kat.py`에서 처리한다.

## 변경 후 점검

저장소 루트에서 `python -B -m unittest discover -s tests -p "test_*.py"`로 회귀 테스트를 실행한다. TALK는 Playwright와 Chromium이 설치된 환경에서 `python -B tests/verify_talk_mockup.py`로 점검한다.
