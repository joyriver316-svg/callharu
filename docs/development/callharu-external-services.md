# 콜하루가 쓰는 외부 서비스 정리

작성: 2026-12-28
기준: `main` 브랜치 코드(커밋 `0046b34` + 작업 중인 변경)를 직접 읽고 정리했다.
범위: 저장소 코드가 **회사 밖으로 연결하는 모든 곳**. 서버 안에서 도는 AI 모델도 함께 적었다(밖으로 나가지 않는다는 점을 구분하기 위해).

확인하지 못한 것: 운영·개발 서버의 환경 변수에 실제로 어떤 키가 들어 있는지는 보지 않았다. "키가 있어야 동작"이라고 적은 항목이 지금 켜져 있는지는 서버에서 따로 확인해야 한다.

---

## 1. 한눈에 보기

| # | 서비스 | 무엇에 쓰나 | 요금 | 쓰는 곳 |
|---|---|---|---|---|
| 1 | **OpenAI** (Realtime API) | 실시간 음성 통화 AI, 통화 비교, 하이브리드 응답 | 유료 (토큰) | 관리 화면의 통화·비교 기능 |
| 2 | **Google Gemini** | 모델 시험(답 고르기 비교) | 유료 (토큰) | 관리 화면 모델 시험 |
| 3 | **Anthropic Claude** | 모델 시험(답 고르기 비교) | 유료 (토큰) | 관리 화면 모델 시험 |
| 4 | **SiliconFlow** | Qwen3-8B 속도·정확도 측정 | 유료 (토큰) | 측정 스크립트만 (서비스에는 안 씀) |
| 5 | **네이버 클로바** (CLOVA Voice / CSR) | 전화 음성 합성·인식 | 유료 | 전화 응대, 음성 미리 듣기 |
| 6 | **네이버 클로바 스피치** (gRPC) | 실시간 음성 인식 실험 | 유료 | 실험실(`labs`)만 |
| 7 | **KAT Cloud** | 070 전화 받기·걸기, 예약 문자, 번호·통화 기록 조회 | 유료 | 전화 응대, 예약 문자, API 테스트 |
| 8 | **솔라피(SOLAPI)** | 카카오 알림톡, 문자(대체 경로), 휴대폰 인증번호 | 유료 | 관리센터 알림, 접수 알림, 목업 |
| 9 | **이메일(SMTP)** | 알림·리포트·비밀번호 재설정 메일 | 메일 서버에 따름 | 관리센터 알림, 접수 알림 |
| 10 | **Hugging Face** | AI 모델 파일 내려받기 | 무료 | 서버 설치 때 한 번 |
| 11 | **GitHub** | llama.cpp 실행 파일 내려받기 | 무료 | 서버 설치 때 한 번 |
| 12 | **Asterisk 교환기** | 내선·통신사 전화 받기 (KAT의 다른 길) | 자체 운영 | 수신 전화 |
| 13 | **서버·도메인·인증서** | 호스팅, `callharu.kr`, HTTPS | — | 배포 |

화면(HTML·JS)이 외부 CDN에서 불러오는 글꼴·스크립트는 없다. 글꼴(Pretendard)은 `web/fonts`에 들어 있다.

---

## 2. AI 모델 호출

### 2-1. 서버 안에서 도는 모델 (밖으로 나가지 않음)

통화 내용과 매장 자료는 기본적으로 서버 안에서만 처리한다. 아래 모델은 설치 때 파일을 한 번 내려받은 뒤(10·11번), 그 뒤로는 외부 연결 없이 돈다.

| 역할 | 모델 | 실행 방식 |
|---|---|---|
| 언어 모델 (답 고르기, 문장 다듬기, 정책 분석, 실시간 코칭) | Qwen3 1.7B (기본) / Qwen3 4B (`CALLBOT_REASONER_MODEL=large`, 운영 서버) | llama.cpp 서버. 코드는 `…/v1/chat/completions`로 부르지만 주소는 서버 안(127.0.0.1)이다 |
| 음성 인식 | Zipformer 한국어(sherpa-onnx), faster-whisper small, SenseVoice | CPU, ONNX |
| 음성 합성 | Supertonic 3 | CPU, ONNX |
| 목소리 변환 | OpenVoice V2 (ONNX) | 기준 음성 파일이 있을 때만 |
| 의미 검색 | paraphrase-multilingual-MiniLM-L12-v2 | CPU, ONNX |

로컬 모델을 부르는 곳: `admin/customer_calls.py`, `admin/live_coach.py`, `admin/live_reason.py`, `admin/parking_live.py`, `admin/policy_center.py`, `admin/policy_designer.py`, `admin/policy_resolution.py`, `admin/policy_review.py`, `admin/project_calls.py`, `admin/supervisor.py`, `admin/voice_trials.py`, `admin/model_trials.py`(`generate_local`), `app/callharu_portal.py`.

개발 PC는 모델을 직접 돌리지 않고 **개발 서버의 모델을 SSH 터널로 빌려 쓴다**(`admin/dev_engine.py`, `scripts/model_link.py`, `scripts/model_client.py`). 우리 서버끼리의 연결이므로 외부 회사 서비스는 아니다. 자세한 내용: `docs/callharu-api-test/local-engine.md`.

### 2-2. OpenAI — 실시간 음성

- **주소**: `wss://api.openai.com/v1/realtime?model=gpt-realtime-2.1` (WebSocket)
- **모델**: `gpt-realtime-2.1` (`admin/compare_calls.py:29`의 `MODEL`)
- **키**: 관리 화면 시스템 설정에서 등록(암호화 저장) 또는 환경 변수 `OPENAI_API_KEY`
- **쓰는 곳**
  - `admin/compare_calls.py` — 통화 비교(로컬 / OpenAI / 하이브리드)
  - `admin/stream_calls.py` — 실시간 스트림 통화, 키 연결 시험
  - `admin/project_calls.py` — 프로젝트 통화
  - `admin/routing.py` — 응답 엔진 고르기(로컬·OpenAI·하이브리드)
- **나가는 정보**: 통화 음성 또는 글, 상담 지시문
- **비용 관리**: `admin/ai_gateway.py`가 한국 시간 기준 월 사용액을 서버에 기록한다. 시스템 설정의 월 예산에 닿으면 로컬 AI로 자동 전환한다("월 API 예산 도달 · 로컬 AI로 전환"). 단가표는 `admin/cost.js`와 `ai_gateway.price`에 같은 값으로 들어 있다.

### 2-3. Google Gemini

- **주소**: `https://generativelanguage.googleapis.com/v1beta/models/<모델>:generateContent` (모델 조회는 `/v1beta/models/<모델>`)
- **모델**: 고정값 없음. 관리자가 시스템 설정에서 모델 ID와 단가를 직접 입력한다
- **키**: 시스템 설정에서 등록(암호화 저장) 또는 `GEMINI_API_KEY`
- **쓰는 곳**: `admin/model_trials.py`(`external`) — 모델 시험, `admin/ai_gateway.py`(`metadata`) — 연결 시험
- **나가는 정보**: 시험용 질문과 후보 문장

### 2-4. Anthropic Claude

- **주소**: `https://api.anthropic.com/v1/messages` (모델 조회는 `/v1/models/<모델>`), 헤더 `anthropic-version: 2023-06-01`
- **모델**: 고정값 없음. 관리자가 모델 ID와 단가를 입력한다
- **키**: 시스템 설정에서 등록(암호화 저장) 또는 `ANTHROPIC_API_KEY`
- **쓰는 곳**: Gemini와 같다 (`admin/model_trials.py`, `admin/ai_gateway.py`)

### 2-5. SiliconFlow

- **주소**: `https://api.siliconflow.com` (`scripts/bench_siliconflow.py`)
- **모델**: `Qwen/Qwen3-8B`
- **키**: `SILICONFLOW_API_KEY` 또는 실행 때 입력 창
- **쓰는 곳**: 질문 분류 속도·정확도를 재는 **측정 스크립트 하나뿐**이다. 서비스 코드에서는 부르지 않는다. 배경 설명은 `docs/models/Callharu-Qwen3-parameters.md`.

---

## 3. 음성 (네이버 클로바)

### 3-1. CLOVA Voice(합성) · CSR(인식)

- **주소**: `https://naveropenapi.apigw.ntruss.com/`
  - 합성: `tts-premium/v1/tts` (목소리 기본값 `nara`, `CG_KAT_SPEAKER`로 바꿈)
  - 인식: `recog/v1/stt?lang=Kor`
- **키**: `NAVER_CLOVA_CLIENT_ID`, `NAVER_CLOVA_CLIENT_SECRET` (서버 환경 변수. 설치 때 `infra/naver_keys.py`가 PC의 값을 서버로 넘긴다)
- **쓰는 곳**
  - `phone/kat_phone.py` — KAT로 들어온 전화의 말하기·듣기
  - `shared/naver_voice.py` — 화면의 음성 미리 듣기 등
- **켜고 끄기**: 관리 화면 시스템 설정의 "음성"에서 `naver` / `local`을 고른다. `CG_KAT_SPEECH=local`이면 기본값이 로컬 모델이다. 키가 없으면 로컬 모델을 쓴다.
- **나가는 정보**: 손님 통화 음성(인식), AI가 읽을 문장(합성)

### 3-2. CLOVA Speech (gRPC)

- **주소**: `clovaspeech-gw.ncloud.com:50051`
- **키**: `NAVER_CLOVA_SPEECH_SECRET`
- **쓰는 곳**: `labs/naver_stt.py` — 실험실 코드만. 운영 전화 경로에서는 쓰지 않는다.

---

## 4. 전화 · 문자

### 4-1. KAT Cloud — 전화

- **받기(미디어 스트림)**: 전화가 오면 **KAT가 우리 서버로** 접속한다. `wss://<도메인>/phone/stream`, G.711 8kHz. 접속마다 서명(HMAC-SHA256)을 확인하고, 서명이 없거나 5분이 지나면 거절한다.
  - 운영: `wss://tel.callharu.kr/phone/stream` (아직 열지 않음)
  - 개발: `wss://tel-dev.callharu.kr/phone/stream` (`CG_KAT_STREAM_URL`)
  - 코드: `phone/kat_phone.py`, `phone/kat_gate.py`(서비스 코드 4자리)
  - 값: `CG_KAT_SECRET` 또는 `CG_KAT_SECRET_FILE`, `CG_KAT_PROJECT`, `CG_KAT_DEFAULT_CODE`
- **API(우리 서버 → KAT)**: `https://api.katcloud.kr`, 헤더 `x-api-key` (`CG_KAT_API_KEY`)
  - `GET /auth-check` — 키 확인
  - `GET /group/{id}/channel` — 번호 목록
  - `GET /group/{id}/numbers/{번호}/routing` — 번호 연결 설정
  - `GET /call-history` — 통화 기록
  - `GET /payment/credit/summary` — 잔액
  - `POST /group/{id}/media-stream/calls` — **실제 전화 걸기** (유료)
  - `POST …/calls/{id}/termination` — 전화 끊기
  - 코드: `app/kat_test.py` — API 테스트 화면 전용. 전화 걸기는 `CG_CALL_ALLOW`에 적힌 번호로만, 서버를 한 번 켠 동안 3번까지, 30초 뒤 자동으로 끊긴다.

### 4-2. KAT Cloud — 문자

- **주소**: `POST https://api.katcloud.kr/message/send`, 결과 조회 `GET /message/send-result/{id}`
- **쓰는 곳**: `app/store_sms.py` — 예약 안내 문자(기본 경로)
- **값**: `CG_KAT_API_KEY`, `CG_KAT_SENDER`(보내는 070 번호), `CG_SMS_PROVIDER`(비우면 `kat`)
- **안전장치**: `CALLHARU_SMS_LIVE=1`일 때만 실제 발송, `CG_SMS_ALLOW`(허용 번호), `CG_SMS_DAILY_LIMIT`(기본 하루 200건). 결과를 알 수 없는 문자는 다시 보내지 않는다.
- 설계: `docs/callharu-sms/design.md`

### 4-3. 솔라피(SOLAPI)

- **주소**: `POST https://api.solapi.com/messages/v4/send-many/detail` (HMAC-SHA256 인증)
- **쓰는 곳**
  - `admin/policy_delivery.py`(`kakao`) — **카카오 알림톡**: 정책 승인 알림, 비밀번호 재설정, 사전 신청 접수, 상담 일정, 리포트 수신 인증. `app/lead_*.py`, `app/studio_*.py`가 이 함수를 거쳐 보낸다.
  - `app/store_sms.py`(`solapi`) — 예약 문자의 **대체 경로** (`CG_SMS_PROVIDER=solapi`일 때)
  - `mockup/sms.py` — 목업의 휴대폰 인증번호 (`.env.sms` 파일의 키. 비어 있으면 보내지 않고 화면에 체험용 번호를 보여 준다)
- **값**: 알림톡은 관리 화면에서 등록(암호화 저장) 또는 환경 변수 `CG_SOLAPI_KEY`, `CG_SOLAPI_SECRET`, `CG_SOLAPI_PF_ID`, `CG_SOLAPI_TEMPLATE_ID`, `CG_SOLAPI_RESET_ID`. 문자는 `CG_SOLAPI_SENDER` 추가.
- **나가는 정보**: 받는 사람 전화번호, 안내 문구·관리번호·인증번호

### 4-4. 이메일 (SMTP)

- **연결**: 관리자가 정한 메일 서버로 직접 접속(포트 465는 SSL, 그 밖은 STARTTLS). 특정 메일 회사에 묶여 있지 않다.
- **쓰는 곳**: `admin/policy_delivery.py`(`mail`), `admin/policy_providers.py`(수신 시험), `app/lead_receipts.py`·`lead_alerts.py`·`lead_routing.py`·`lead_follow.py`·`lead_appointments.py`
- **값**: 관리 화면에서 등록 또는 `CG_SMTP_HOST`, `CG_SMTP_PORT`, `CG_SMTP_FROM`, `CG_SMTP_USER`, `CG_SMTP_PASSWORD`
- **나가는 정보**: 받는 사람 주소, 알림 종류, 관리번호, 인증번호

### 4-5. Asterisk 교환기

- KAT를 쓰지 않을 때 전화를 받는 다른 길이다. 교환기가 AudioSocket·FastAGI로 우리 서버의 로컬 포트에 붙는다(`phone/inbound_phone.py`).
- 우리가 직접 운영하는 장비이지만, 바깥 전화를 받으려면 통신사 번호와 트렁크가 필요하다. 설명: `docs/development/INBOUND.md`.

---

## 5. 설치 때만 내려받는 곳

서비스가 돌 때는 연결하지 않는다. 모든 파일은 버전(리비전)이 고정되어 있고, 일부는 해시로 검증한다.

### Hugging Face (`huggingface.co`)

| 저장소 | 내용 | 코드 |
|---|---|---|
| `k2-fsa/sherpa-onnx-streaming-zipformer-korean-2024-06-16` | 한국어 음성 인식 (약 140MB) | `shared/setup_models.py` |
| `Systran/faster-whisper-small` | Whisper 음성 인식 (약 470MB) | `shared/setup_models.py` |
| `supertone-oss-archive/supertonic-3` | 음성 합성 (약 400MB) | `shared/setup_models.py` |
| `csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17` | SenseVoice 음성 인식 | `shared/setup_sense.py` |
| `Qwen/Qwen3-4B-GGUF` | 언어 모델 큰 것 (약 2.5GB) | `shared/setup_policy.py` |
| `unsloth/Qwen3-1.7B-GGUF` | 언어 모델 작은 것 (약 1.1GB) | `shared/setup_policy.py` |
| `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | 의미 검색 | `shared/setup_policy.py` |
| `moonbox-dev/OpenVoiceV2-ONNX` | 목소리 변환 | `shared/reference_voice.py` |

### GitHub (`github.com`)

- `ggml-org/llama.cpp` 릴리스 `b13146` (CPU용 실행 파일, SHA-256 검증) — `shared/setup_policy.py`
- 소스 저장소 자체(git)

### 그 밖

- **PyPI** — 파이썬 패키지 설치 (`requirements*.txt`, `Dockerfile`)
- **Docker Hub** — 기본 이미지 `python:3.11-slim` (`Dockerfile`, `infra/Dockerfile.dev-db-app`)

---

## 6. 서버 · 주소 · 인증서

| 항목 | 내용 |
|---|---|
| 서버 | 공용 리눅스 서버에 Docker로 올린다(`infra/compose.yaml`, `infra/compose.dev.yaml`). 앞단은 공용 nginx(`nginx-proxy`) |
| 데이터베이스 | MariaDB — **우리 서버 안**의 컨테이너. 외부 DB 서비스는 쓰지 않는다 |
| 운영 주소 | `callharu.kr`(홈페이지와 고객 화면), `admin.callharu.kr`, `tel.callharu.kr` (아직 열지 않음 — `docs/callharu-domain/plan.md`) |
| 개발 주소 | `dev.callharu.kr`(홈페이지와 고객 화면), `admin-dev.callharu.kr`, `tel-dev.callharu.kr`(전화 전용) |
| HTTPS 인증서 | `*.callharu.kr` 와일드카드 인증서를 구매해 서버에 직접 올린다(`scripts/Setup-Callharu-HTTPS.cmd`). 자동 발급(Let's Encrypt)은 쓰지 않는다 |
| 접속 | 배포와 관리자 긴급 접속은 SSH 터널 (`scripts/*.cmd`) |

---

## 7. 연결만 있고 호출은 없는 것

- **네이버 예약** — 매장이 적어 둔 예약 주소(`booking.naver.com/…`)를 화면과 안내에 **링크로만** 보여 준다(`app/store_booking.py`의 `naverUrl`). 네이버 예약 API를 부르지 않는다.
- **OpenAI 가격 문서 주소** — `admin/cost.js`에 출처로 적혀 있을 뿐 접속하지 않는다.

---

## 8. 키를 두는 곳

| 방식 | 대상 |
|---|---|
| 서버 환경 변수 파일 (`~/callharu*/secrets/env`) | 네이버 클로바, KAT, 솔라피(문자), DB 비밀번호 |
| 서버 파일 (`CG_KAT_SECRET_FILE`) | KAT 미디어 스트림 서명값 |
| 관리 화면에서 입력 → DB에 암호화 저장 (`admin/policy_providers.protect`) | OpenAI·Gemini·Claude 키, SMTP 비밀번호, 솔라피(알림톡) 키 |
| PC의 `.env.sms` (Git 제외) | 목업 인증번호용 솔라피 키 |

`app/api_catalog/services.json`에 따르면 **개발 서버에는 외부 AI(OpenAI 등)·이메일·알림톡 키를 넣지 않았다.** 개발 서버에서 이 기능들은 "미설정"으로 답한다.

---

## 9. 손님 정보가 회사 밖으로 나가는 경우

| 나가는 정보 | 받는 곳 | 조건 |
|---|---|---|
| 통화 음성 | 네이버 클로바 | 시스템 설정의 음성이 `naver`일 때 |
| 통화 음성·대화 내용 | OpenAI | 응답 엔진이 OpenAI·하이브리드이거나 통화 비교를 돌릴 때 |
| 통화 음성 (전화망 자체) | KAT Cloud | KAT 번호로 오가는 모든 전화 |
| 손님 전화번호 + 예약 안내 문구 | KAT Cloud 또는 솔라피 | 예약 문자 발송이 켜져 있을 때 |
| 담당자 전화번호·이메일 + 알림 내용 | 솔라피, 메일 서버 | 알림 설정을 켠 경우 |
| 시험용 질문·문장 | Gemini, Claude, SiliconFlow | 관리자가 모델 시험·측정을 돌릴 때 |

음성을 `local`로, 응답 엔진을 로컬로 두면 통화 내용은 KAT 전화망을 빼고는 서버 밖으로 나가지 않는다.

---

## 10. 관련 문서

- `docs/callharu-api-test/external.md` — API 테스트 화면의 외부 서비스별 보기 (설계와 결과)
- `docs/callharu-api-test/local-engine.md` — 로컬 PC가 개발 서버 엔진을 빌려 쓰는 방법
- `docs/callharu-sms/design.md` — 예약 문자 (KAT·솔라피 비교와 결정)
- `docs/development/INBOUND.md` — Asterisk·KAT 전화 수신 설정
- `docs/development/POLICY_NOTIFICATIONS.md` — 알림(이메일·알림톡) 설정
- `docs/guides/COMPARE.md` — OpenAI 통화 비교
- `docs/callharu-domain/plan.md` — 주소 체계
