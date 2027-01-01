# 콜하루 품질관리 센터 · 사무실 PC 인수인계

> [소스 경로 안내](../callharu-source-layout/README.md) · [품질관리 S01~S06](../../quality/README.md) · [TALK](../guides/Callharu-TALK.md)
> 아래 기록의 이전 모듈 경로는 현재 폴더 안내를 참고한다.

**최신 기준 2026-12-31 · 집 PC → 사무실 PC · 다음 작업은 S01 기존 매장 기준정보 연동**

이 파일의 첫 번째 구역을 먼저 읽는다. 아래 ‘이전 작업 기록’의 S05 시작 지시, 예전 메뉴 위치, 예전 실행 경로는 과거 기록이다. 현재 사용자의 요청 범위를 우선한다. 이 인계는 개발 준비까지이며 포털 실매장 연동은 아직 구현하지 않았다.

## 사무실에서 Codex에 전달할 시작 문장

> docs/handoff/CODEX_HANDOFF.md의 최신 사무실 인수인계와 docs/callharu-api-test/s01-handoff/Callharu-Store-Integration.md를 읽고 현재 작업본을 확인해줘. 기존 등록 정보를 재사용하는 S01 1차 연동을 가상 매장 두 곳의 파일 입력부터 구현하고 검증해줘. 기존 가상 매장과 업종 예시는 유지하고, 충돌·누락·비공개·만료 항목은 오안내하지 않도록 해줘. 실제 개발·운영 서버와 DB는 접속하거나 변경하지 말고 로컬에서만 작업해줘. 개발 서버에 배포하지 마.

## 1. 외장하드에서 먼저 확인

- 외장하드의 Callharu 폴더가 작업 원본이다. 집에서는 F 드라이브였지만 사무실에서는 문자가 달라도 된다. 이 파일과 scripts, app, tests, docs가 있는 폴더를 워크스페이스로 연다.
- 집에서 확인한 Git HEAD는 02528a2다. 미커밋 수정과 Git 미추적 파일이 다수이며 실제 기능이 여기에 포함된다. HEAD만 복원하면 작업이 빠진다. 초기화, clean, 강제 체크아웃, 덮어쓰기, 자동 병합을 하지 않는다. 먼저 작업 디렉터리 전체를 보존한다.
- 최신 설계 [Markdown](../callharu-api-test/s01-handoff/Callharu-Store-Integration.md) 및 [16쪽 PDF](../callharu-api-test/s01-handoff/Callharu-Store-Integration.pdf). 8~13쪽은 우선순위·입력·캐시 설계, 15~16쪽은 시험과 개발 순서다.
- [이전 31쪽 가이드](../callharu-api-test/s01-handoff/Callharu-S01-Developer-Guide.pdf)는 음성 응답 개선 이력과 실험 참고용이다. 당시 제안 중 가상 매장, 템플릿, 부분 재합성, 메뉴 개편은 이후 구현됐다.
- [가상 매장 데이터](../callharu-api-test/s01-handoff/store-fixtures.v1.json)는 문서용 예시다. 아직 8033에서 직접 읽을 수 없다. [핵심 파일 점검표](../callharu-api-test/s01-handoff/office-files.sha256)는 집에서 떠난 시점의 상대경로와 SHA-256이다. 변경 감지용이며 백업은 아니다.

PowerShell에서 저장소 루트에 위치한 뒤 아래처럼 점검한다. Git이 소유권 경고를 내면 해당 경로의 소유권을 확인하고 신뢰한 경로에만 명령별 예외를 적용한다.

```powershell
Get-Location
git rev-parse --short HEAD
git status --short --untracked-files=all
$docs = 'docs/callharu-api-test/s01-handoff'
$issues = foreach ($line in Get-Content "$docs/office-files.sha256" -Encoding UTF8) {
    $expected, $file = $line -split '  ', 2
    if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { "MISSING $file" }
    elseif ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $expected) { "CHANGED $file" }
}
$issues
Get-Content "$docs/store-fixtures.v1.json" -Raw -Encoding UTF8 | ConvertFrom-Json | Select-Object schemaVersion,source
```

점검 결과가 비어 있으면 목록에 담긴 파일은 일치한다. 다르면 사무실 작업과 집 작업의 차이를 검토한다. 파일을 자동 교체하지 않는다.

## 2. 집에서 완료한 범위와 남은 작업

| 상태 | 내용 |
|---|---|
| 완료 | 8033 로컬 S01의 Zipformer·SenseVoice, Supertonic 3, Qwen 스트리밍, 적응형 버퍼, 고정 안내 및 의도별 재생, 미등록 질문 검토, 전문용어와 엑셀 관리 |
| 완료 | S01 가상 매장·템플릿·음성 선택 갱신, 이력·메뉴 개편, 응답 상세, 캐시 재합성, 로컬 업종별 분석 |
| 확인만 완료 | 기존 포털 기준정보 관리 화면·저장 API·논리 스키마와 상담 경로 분석. 집에서는 포털 매장 실데이터 및 서버 배포 상태 미확인 |
| 다음 구현 | 기존 자료의 읽기 전용 통합 조회, 파일 입력, 안정적인 상품 연결, 출처와 버전, 가격 의미, 검증·충돌·캐시 무효화, S01 연결 |
| 후속 UI 요청 | 유효한 관리자 인증이 있으면 검토 목록 즉시 열기, 권한 만료·로그아웃 처리, 초와 ms 동시 표시, 업종·매장·기간·버튼 한 줄 정렬, 이중 테두리와 다른 화면의 저장 알림 정리 |
| 별도 협의 | 실제 포털 읽기 API 및 운영 경로 적용. 이번 인계 자체로 서버·DB 접근이나 배포를 승인한 것은 아니다. |

## 3. 사무실 PC 실행 환경

외장하드에 코드가 있어도 집 PC의 사용자별 설치 파일은 자동 이동되지 않는다. 집 PC의 앱은 사무실에서 새로 실행해야 한다. 기존 사무실 환경을 먼저 검사하고 경로를 조정한다.

| 종류 | 집 PC 기준 위치 또는 조건 |
|---|---|
| Python | Windows Python 3.11.9, %LOCALAPPDATA%/Callharu/s05-env/Scripts/python.exe. 저장소 .venv는 다른 사용자 경로를 참조할 수 있다. 가상환경 디렉터리를 복사해 사용하지 않는다. |
| 8033 DB | 개발 서버 MariaDB `callharu_dev`의 `quality_` 테이블. PC 실행도 같은 DB를 쓰고, 자동 테스트만 같은 서버의 격리 스키마를 사용한다. [DB 연결 방식](../development/mariadb.md) |
| 고정 음성 | 같은 quality 폴더의 s01-fixed. 일부 브라우저 회귀 시험은 이 폴더가 있어야 실행된다. |
| STT | 프로젝트 .models/zipformer-ko 폴더가 있으면 .models가 기준이다. 없으면 %LOCALAPPDATA%/Callharu/dev-64ec3c6/.models 사용. zipformer-ko와 sensevoice-ko를 같은 기준 폴더에서 확인한다. |
| TTS | %LOCALAPPDATA%/Callharu/models/supertonic-3 |
| LLM | %LOCALAPPDATA%/Callharu/models/qwen3-0.6b/qwen.gguf 및 qwen3-8b/qwen.gguf |
| S03 의미 검색 | STT 기준 폴더의 policy-embed/tokenizer.json, onnx/model_quint8_avx2.onnx 및 pypdf, tokenizers 등 확인. 집 PC에서는 실제 임베딩 검증 미완료 |
| 별도 보관 | 관리자 코드, 외부 API 키, 쿠키, Windows 자격 증명, 개인 녹음 및 브라우저 설정은 공유 자료에 포함하지 않았다. 사무실에서 기존 계정과 승인된 인증 절차를 사용한다. |

집 PC에서 확인한 주요 패키지 버전은 FastAPI 0.170.5, uvicorn 0.58.0, websockets 17.4, numpy 2.4.6, soxr 1.2.0, sherpa-onnx 2.0.4, onnxruntime 1.32.0, supertonic 1.3.1, llama-cpp-python 0.3.38, webrtcvad-wheels 2.0.14, Playwright 1.66.1, openpyxl 3.1.5, pywin32 312다. 전체 잠금 파일은 아니다. 테스트 브라우저는 Chrome이다.

```powershell
$py = Join-Path $env:LOCALAPPDATA 'Callharu/s05-env/Scripts/python.exe'
Test-Path -LiteralPath $py
Get-NetTCPConnection -LocalPort 8033 -State Listen -ErrorAction SilentlyContinue
# Python 경로를 확인한 후에만 아래 명령을 실행한다.
& $py -I -B -c "import importlib.util as u; print({m:bool(u.find_spec(m)) for m in ['fastapi','uvicorn','websockets','numpy','soxr','sherpa_onnx','supertonic','llama_cpp','playwright','pypdf','tokenizers']})"
# 8033이 비어 있고 로컬 실행 환경이 준비된 경우
& $py -I -B scripts/local_mic.py
```

브라우저는 http://127.0.0.1:8033/?mode=practice&model=qwen8_live&buffer=intent#s01 로 연다. 8033은 루프백 전용이다. 포트가 사용 중이면 기존 프로세스와 작업을 확인하고 임의 종료하지 않는다. 고정 음성이 없으면 로컬 합성·재인식 모델 준비 후 별도 창에서 `& $py -B scripts/quality_mic_voice.py`로 공개 예시 음성을 준비할 수 있다.

**연결 경계** — scripts/start/local/local_portal.py는 개발 MariaDB 및 원격 음성 환경과 관련된다. 첫 작업에서 이를 실행하거나 8030, 개발 DB, 외부 API를 호출할 필요가 없다. 파일 기반 단위 시험은 음성 모델과 계정이 없어도 진행하도록 분리한다. GPT 등 외부 모델 시험은 기존 요청에 따라 모의 응답을 쓴다.

## 4. 다음 개발자가 읽을 코드

| 역할 | 파일·진입점 |
|---|---|
| 매장 설정·자료 | app/shop_setup.js의 rules, items, app/shop_service.py의 get_shop, scripts/start/local/local_shop.py의 load·materials, scripts/start/local/local_materials.py의 indexed·menu_entry |
| 원본과 버전 | app/callharu_portal.py의 SCHEMA·current·consult, shared/sqlstore.py, app/store_booking.py의 config·save_config, app/salon.py의 active·respond, app/studio_knowledge.py의 sources |
| 기존 안내·예약 | app/store_guidance.py의 guidance·bind·lookup·shop_reply, app/store_schedule.py의 Policy·windows·available, app/store_booking_settings.js |
| S01 답변 경로 | scripts/local_mic.py → quality_mic_asr.py → quality_fixed.reply·resolve → quality_shops.parts → quality_mic_voice.play 또는 generated. 매장 미선택 시 기존 예시 경로를 유지한다. |
| 저장·캐시·통계 | scripts/quality_store.py, quality_shops.py의 definitions·sentences·save, quality_cache.py, quality_fixed_review.py, quality_terms.py |
| UI | scripts/mic/index.html, center.js, workspace.js·css, mic.js, shops.js, fixed.js, terms.js. #shops, #templates, #fixed, #terms, #cache, #coverage, #questions, #failures, #latency |
| 권한 | scripts/quality_auth.py, quality_fixed_review.admin, quality_terms.reviewer. 질문 검토와 용어 관리 권한이 다르다. 관리자 코드 파일을 브라우저로 자동 전달하거나 인증을 제거하지 않는다. |

## 5. 첫 작업을 작게 나누는 순서

1. 문서 예시 JSON으로 가상 매장 두 곳의 실패 시험부터 작성한다. 테스트는 임시 디렉터리와 별도 DB를 쓰고 공유 개발 DB에 시험 데이터를 넣지 않는다.
2. 원본 로더와 공통 조회 함수를 분리한다. 제안 입력은 매장 키, 기준 시각, 질문·의도, 서비스·옵션 및 상태다. 출력은 확인된 값, 문장, 근거, 버전, 확인 필요 사유, 적용 가능한 캐시 키다. 웹·음성·LLM 없이 단위 시험이 가능해야 한다.
3. 포털과 동일한 영업시간 및 승인 규칙을 재사용한다. 가게 설정·예약·승인 정책의 중복은 자동 덮어쓰기하지 않는다. 날짜 예외, 비공개, 미등록, 충돌, 삭제, 초안, 시작 가격을 확인한다. 이름 또는 행 번호만으로 상품을 결합하지 않는다.
4. 8033에 가상·파일·향후 인증 연동 출처를 구분한다. 기존 로컬 가상 매장 편집과 데이터는 유지한다. 외부 스냅샷에는 원본 편집 대신 원본 위치와 검증 결과를 제공한다. 매장 미선택 시 업종 예시임을 표시한다.
5. 동일한 문장과 음성 설정이면 캐시를 재사용한다. 외부 원본이 바뀌면 이전 금액 재생을 즉시 차단한다. 늦게 끝난 이전 합성 작업이 새 결과를 덮지 못하게 한다. 실제 예약 가능 여부는 파일만으로 답하지 않는다.
6. 16쪽 문서의 15쪽 14건과 권한·로그 검사를 구현한다. 기존 대비 첫 음성, 본답변, 구간 대기, 정확도, 합성 건수, 무관 음성 불변을 보고한다. 기능을 끄면 기존 가상 매장 경로로 돌아갈 수 있게 한다.

## 6. 집에서 확인한 시험과 재실행 순서

집 PC에서는 각 작업 단계에서 아래 시험을 통과했다. 동일 시점의 전체 자동 시험이나 사무실 PC에서의 재현을 의미하지 않는다. Chrome과 모델이 필요한 시험은 환경 준비 후 수행한다. 동일 포트를 사용하는 시험은 순차 실행한다.

```powershell
& $py -B tests/verify_s01_routes.py
& $py -B tests/verify_s01_workspace.py
& $py -B tests/verify_s01_shops_ui.py
& $py -B tests/verify_s01_shops.py
& $py -B tests/verify_s01_shops_audio.py
& $py -B tests/verify_fixed_admin.py
& $py -B tests/verify_fixed_review.py
& $py -B tests/verify_term_review.py
& $py -B tests/verify_mic_ab.py
& $py -B tests/verify_short_speech.py
& $py -B tests/verify_stt_quality.py
& $py -B tests/verify_answer_quality.py --mock-embedding
& $py -B tests/verify_tts_quality.py
```

- 집 PC의 기존 S01 가상 매장 3곳 문장 대조는 23/23, 별도 합성 질문 웹소켓 검증은 4/4였다. 실제 사람의 마이크 검증 또는 신규 연동 결과로 인용하지 않는다.
- 기존 고정 답변과 가상 매장별 답변은 각 36회, 첫 PCM 전송 중앙값 6.75ms와 7.18ms였다. 인식·스피커 재생 구간은 제외됐다. 새 연동은 다시 측정한다.
- Chrome 1366×768, 1280×640, 1024×600, 390×844에서 상담 시작 버튼이 첫 화면에 보였다. 기능 추가 후 높이를 재검증한다.
- S03 실검색은 집 PC에서 패키지와 모델 누락으로 통과하지 않았다. --mock-embedding은 화면 흐름 검증용이다. 환경이 갖춰지면 옵션을 빼고 실제 로컬 의미 검색을 재검증한다. S04 외부 응답과 외부 음성 API는 모의 경로로 구분한다.

---

# 이전 작업 기록 · 아래는 시간순 이력

아래 기록은 기존 내용과 기술적 참고사항을 보존하기 위해 남겼다. 현재 작업은 맨 위 최신 기준을 따른다.

# 콜하루 품질 관리 센터 — 집 PC 작업 인수인계

이 폴더가 작업 원본이다. 사용자가 외장하드로 직접 가져왔다. 이전 채팅 없이도 아래 상태에서 이어서 개발한다. 한국어로 응답한다.

## 이번에 이어갈 요청

“S05 음성 합성 자연스러움 테스트를 개발해줘. 업종별로 네이버 CLOVA, 자체 음성 모델, OpenAI의 음성을 직접 들어보고 비교할 수 있도록 해줘. 개발 서버에는 배포하지 말고 로컬에서만 진행해줘.”

- 로컬 작업만 한다. 배포, 원격 변경, GitHub 업로드는 요청하지 않았다. 사용자는 개발 DB·암호화·AI 인증 키의 PC 복사를 거절했다. 비밀 키를 가져오지 않는다.
- 기준 main 02528a29fb5d3ff89668d7579cee4d9c21238ef3. 다수의 수정 및 미추적 파일이 실제 작업이다. git status부터 확인하고 초기화, 정리, pull로 덮어쓰지 않는다. GitHub 사본만으로는 이어갈 수 없다.
- S01 잡음 A/B, S02 음성 인식, S03 답변 정확도, S04 응답 속도·안정성은 기존 구현이다. docs/callharu-api-test/quality-center.md 참고. 공통 로그인, 실행 이력, 개선 조치, 두 건 비교, 자동 저장, JSON 보기·복사·다운로드를 보존한다.

## 중단 지점 — S05 미완성

1. scripts/quality_tts.py, scripts/quality_store.py, scripts/local_mic.py, scripts/mic/index.html 및 center.js에 S05 백엔드, 양식과 연결 코드를 일부 작성했다. import와 인사말 로딩만 확인했다. S05 런타임·실제 합성은 검증하지 않았고 사무실의 기존 서버도 이 변경으로 재시작하지 않았다.
2. **scripts/mic/voices.js가 아직 없다.** HTML과 서버가 이미 이 파일을 참조하므로 먼저 작성한다. center.js가 기대하는 voiceBusy, voiceLabel, voiceScore, voiceDescribe, voiceRepeat, voiceCompare를 구현한다. speed.js와 stt.js의 UI 패턴 및 기존 전역 audio 재생 중복 방지, data-json, data-repeat, data-fix를 활용한다. center.css에 반응형 스타일 추가.
3. GET /quality/voices는 업종별 첫 인사말 맵. POST /quality/voices는 ref(UUID), sector, engines(api/own/llm 중 2~3개), mode(trial 또는 file)를 받는다. trial은 consent=true 필수. file은 text 및 clips[엔진]에 8kHz 모노 signed PCM16 little-endian base64, 0.5~20초. Web Audio로 파일을 변환하고 길이와 무음을 검증한다. 집에서 8030 없이도 파일 모드 비교가 가능해야 한다.
4. 결과는 서버 MariaDB 저장. GET /quality/voices/{run_id}/{engine}으로 WAV 재생. 3개 플레이어와 각 음성의 자연스러움·발음 명료도·억양 및 쉼을 1~5점으로 직접 평가. POST /quality/ratings에 run과 scores[engine]={natural,pronunciation,rhythm} 제출. 초기 보류, 평가 후 평균 4점 기준은 구현 중 선택한 가정이다. 일부 실패 표시, 재생/재평가, 점수 비교, 개선 방안, 이력·JSON 연동을 검증한다. 원음은 JSON 제외. 평가 저장 후 refreshHistory와 상세 화면을 동기화한다.
5. 기존 8030에는 세 엔진에 임의 문장을 보내는 공통 TTS 전용 API를 찾지 못했다. 대신 기존 /api/callback의 via=mic 과 /phone/talk/{token}으로 마이크 입력 없이 업종별 동일한 녹음 안내와 첫 인사만 수신한다. phone/callback_call.py 및 app/callback.py 참고. 8 kHz PCM 320바이트 프레임, 첫 인사 뒤 12초 후 다음 무응답 멘트, 현재는 프레임 공백 2초를 종료로 추정한다. 문장 일치와 잘림, 호출 제한, 부분 실패 확인 필요. 이 경로는 외부 과금 및 개발 앱에 체험 기록·음성 저장이 발생하므로 사용자가 화면에서 명시적으로 동의하고 시작할 때만 사용한다. 자동 검증은 격리 DB와 모의 응답을 쓴다. 개발 서버 배포 금지.
6. S05 전용 테스트를 추가하고 S01~S04 회귀 테스트와 문서 업데이트까지 진행한다. 실제 호출과 모의 검증을 구분해 보고한다.

## 집 PC 실행 환경

- Windows 프로젝트 루트 기준. 기존 가상환경이 작동하지 않으면 집 PC에서 별도 가상환경을 만든다. scripts/local_mic.py의 의존성은 fastapi, uvicorn, websockets(asyncio.client 지원), numpy 등. 실행 예시는 .venv\Scripts\python.exe -I -B scripts/local_mic.py 이며 http://127.0.0.1:8033/#tests 또는 /#s05 를 연다. 첫 로그인 창에서 ‘로그인 없이 로컬 테스트’ 선택 가능.
- 기존 8030은 사무실 PC의 SSH 연결이다. 외장하드에 따라오지 않는다. 연결 없이 로컬 파일과 모의 테스트부터 진행한다. 센터 로그인 세션은 프로세스 메모리에만 유지된다.
- 예전 사무실 PC의 측정 기록과 녹음은 소스에 포함되지 않는다. 신규 평가는 개발 서버 MariaDB에 기록한다. S02와 로컬 의미 검색 모델도 별도 .models 경로를 사용하며 집에 없을 수 있다. 이를 이유로 S05 개발을 멈추지 않는다.
- 테스트는 Playwright와 Chrome이 있는 Python에서 tests/verify_mic_ab.py, tests/verify_answer_quality.py, tests/verify_stt_quality.py. 일부는 .venv/Scripts/python.exe를 별도 호출한다. 테스트용 새 포트와 임시 DB를 사용하고 실제 계정·녹음을 테스트에 사용하지 않는다.

## 집 PC 후속 작업 완료 — 위 중단 지점 이후의 최신 상태

- S05 파일 비교, 체험 합성 연결, 재생, 채점·재평가, 이력 비교, 개선 조치와 JSON 연동을 구현했다. 사용법과 판정 기준은 docs/callharu-api-test/quality-center.md 참조.
- 집 PC PowerShell에서 프로젝트 루트 기준 `& "$env:LOCALAPPDATA\Callharu\s05-env\Scripts\python.exe" -I -B scripts/local_mic.py`로 시작한다. 로컬 주소는 http://127.0.0.1:8033/#s05 이다. 기존 .venv는 보존했다.
- tests/verify_tts_quality.py와 S01 통과. S02·S03은 로컬 모델이 없어 인식과 의미 검색을 모의 처리한 상태에서 S02~S04 회귀 흐름을 확인했다. 기존 테스트 파일은 그대로 두었다.
- 실제 8030 합성, 제공자별 발음·잘림은 확인하지 않았다. 다음 검증은 연결 가능한 환경에서 사용자가 비용과 기록에 동의할 때 진행한다. 개발 서버 배포나 원격 변경은 하지 않았다.

## 추가 완료 — S05 직접 합성 (최신)

- 8030 없이 http://127.0.0.1:8033/#s05 에서 직접 합성한다. 바로 접속하면 로그인과 8030 자동 상태 조회를 생략한다. 기존 체험 연결과 파일 비교도 유지했다.
- 집 PC 전용 s05-env에 Supertonic 3, soxr, pywin32를 설치했다. F1 한국어 합성 및 Chrome 재생 확인. 설치 경로와 재실행은 docs/callharu-api-test/quality-center.md 참고.
- 별도 Windows 자격 증명 관리자에 네이버와 OpenAI 키를 개별 등록한다. 회사 키를 사용하지 않는다. 유료 합성은 화면 동의 후 진행한다. 사용자 키는 등록하지 않았고 두 외부 API는 모의 응답으로만 검증했다.
- tests/verify_tts_quality.py의 CALLHARU_TEST_DIRECT=1 검증 통과. 같은 문장과 설정이면 기존 음성을 재사용한다. 저장된 음성 다시 듣기는 API 키 없이 동작한다. 개발 서버 배포 없음.

## 최신 — S05 개발 서버 첫 인사 모드

- http://127.0.0.1:8033/?mode=dev#s05 에서 개인 키나 8030 없이 업종별 첫 인사를 비교한다. CLOVA와 OpenAI는 dev.callharu.kr의 기존 /api/callback 및 /phone/talk/{token} 경로를 HTTPS와 WSS로 사용한다. 자체 모델은 집 PC의 Supertonic 3이다. 자유 문장은 직접 합성 모드에서만 외부 엔진별 개인 키를 사용한다.
- 개발 서버 GET /api/callback에서 mic, api, llm 지원을 확인했다. 서버에 배포하지 않았다. 실제 체험 호출은 기록 저장과 과금이 발생할 수 있어 화면에서 사용자가 동의 후 시작할 때만 진행한다. S05 Chrome 검증에서 개발 서버 HTTPS/WSS는 모의 응답을 사용하고 자체 합성은 실제 실행했다.

## S03·S04 로그인 경로 수정

집 PC는 로그인 창에서 개발 서버(dev.callharu.kr, HTTPS)를 선택한다. 8030 앱은 별도 선택이다. 로그인과 세션별 요청 경로는 모의 서버로 검증했다. 실제 개발 서버는 비로그인 상태에서 권한 확인 API의 401 응답만 확인했다. 실제 계정 로그인과 유료 호출은 하지 않았다.

## S01 상담 서버 선택

개발 서버가 기본이며 8030도 선택할 수 있다. 실제 상태 조회와 Chrome에서 모델 2개, 음성 엔진 3개를 확인했다. 상담 시작과 음성 중계는 tests/verify_mic_ab.py의 모의 연결로 확인했다.

## S02 집 PC 설치 및 검증 완료

집 PC에 Zipformer와 SenseVoice를 설치했다. 이전의 S02 모델 미설치 안내는 더 이상 해당하지 않는다. 기존 s05-env에서 실제 모델로 tests/verify_stt_quality.py 및 --all-samples 검증 통과. 9개 업종 26개 음원 모두 두 모델에서 인식 결과가 나왔다. 품질 기준 통과는 Zipformer 20건, SenseVoice 19건이다. 검증은 임시 DB에서 수행했고, 로컬 8033 화면에서도 두 모델이 활성화된 것을 확인했다. 사용법은 docs/callharu-api-test/quality-center.md 참고.

## S01 짧은 말 인식 개선

- http://127.0.0.1:8033/?mode=practice#s01 에서 무과금 로컬 인식 연습. 개발 서버의 자체 음성 모델 선택 시 로컬 인식 개선을 기본 사용하며, 기존 로그인 세션으로 인식 문장만 상담 API에 보내고 Supertonic으로 읽는다. 개선을 끄면 기존 마이크 중계다.
- scripts/quality_mic_asr.py, scripts/mic/mic.js 및 tests/verify_short_speech.py 참고. 업종별 전문용어는 브라우저 저장소에 저장한다. 테스트용 F1 합성 음원과 실제 사용자 발화는 구분한다. 서버 배포 없음.


### S01 반복 인식 실패 후보 검토 (로컬 8033)

- S01 자체 음성 인식 개선 및 이 PC 연습에서 자동 수집을 지원한다. 기본으로 켜져 있고 선택은 브라우저에 유지된다. 짧은 발화의 최종 인식이 실패한 경우에만 최초 모델별 한글 후보(1~12자)를 업종별로 집계한다. 같은 발화의 동일 후보는 한 번만 센다. 원음과 대화 전문은 후보 DB에 저장하지 않는다. 결과가 없으면 단어를 추측하지 않는다.
- 같은 업종에서 2회 이상 나온 후보는 /#terms 에서 기존 품질센터 admin 로그인 후 검토한다. 1회 후보는 30일 후 다음 유효 후보 수집 시 정리한다. 승인·제외 항목은 다시 검토할 수 있고 처리 이력을 페이지 단위로 표시한다.
- 승인 표기를 수정해 등록하면 서버 MariaDB에 저장된다. 업종별 추가 개수 제한 없이 브라우저 개인 목록과 합쳐 다음 S01 인식 개선 대화부터 사용한다. 잘못 들은 표현을 강제 치환하지 않는다. 개발 서버 및 S02 원본 모델에는 반영하지 않는다.
- tests/verify_term_review.py 는 임시 DB, 모의 세션과 모델 출력, 로컬 WebSocket 및 Chrome으로 검증한다.

### S01 관리자 직접 등록과 사전 편집

로컬 8033의 전문용어 관리(#terms)에서 admin은 자동 수집 이력이 없는 업종에도 한글 1~12자 용어를 직접 추가할 수 있다. 통합 사전에서 직접 등록 및 후보 승인 용어를 수정하거나 확인 후 삭제한다. 후보 승인 용어 삭제 시 후보는 제외로 이동한다. 업종별 추가 개수 제한은 없으며 기본 용어와 중복은 허용하지 않는다. 브라우저 개인 목록은 S01에서 별도로 관리한다. 변경 이력은 서버 MariaDB에 남는다.

### S01 기본 사전 관리

로컬 8033 전문용어 관리(#terms)의 첫 화면은 통합 사전이다. 하나의 업종 선택으로 조회와 등록 대상을 지정하고 같은 목록에서 수정·삭제한다. 기본 용어, 직접 등록, 자동 수집 승인 표지로 출처를 구분한다. 전체 업종을 선택하면 모든 업종을 조회할 수 있으며 직접 등록 시에는 업종을 지정한다. 9개 업종 105개 초기 항목은 원래 순서대로 표시한다. 음식점의 유아의자와 아기의자는 인식 규칙에 맞춰 공백을 제거한다. admin의 수정과 삭제는 서버 MariaDB mic_defaults에 원래 단어별로 기록된다. 삭제한 기본 용어 보기에서 최초 표기로 복원할 수 있다. 업종별 추가 개수 제한은 없다. 같은 업종의 기본 및 추가 사전 사이의 중복은 제한한다.

다음 인식 개선 대화부터 최신 기본 사전을 읽는다. 개인 목록을 따로 저장한 브라우저는 기존처럼 개인 목록을 우선하며 S01의 기본값 복원으로 현재 기본 사전을 다시 사용한다. 모든 기본 용어를 지워도 별도 추가 용어가 없으면 힌트 없이 인식한다. 변경은 S01 로컬 인식에 한정된다.

### 통합 사전 검색 및 출처 필터

전문용어 관리의 통합 사전에서 현재 등록 표기를 부분 검색한다. 검색어의 공백은 무시한다. 선택한 업종과 출처(전체 출처, 기본 용어, 직접 등록, 자동 수집 승인)를 함께 적용하고 일치 건수와 해당 업종의 전체 건수를 표시한다. 초기화는 업종을 유지한다. 검토 대기와 처리 이력에는 검색 조건이 적용되지 않는다. 직접 등록을 완료하면 새 용어를 볼 수 있도록 검색어와 출처를 초기화한다.

### S01 통합 사전 엑셀 일괄 등록 및 다운로드

로컬 8033 admin 전용이다. 엑셀 다운로드는 현재 업종, 출처, 검색 조건에 맞는 등록 용어를 내보낸다. 엑셀 일괄 등록에서 빈 양식을 받을 수 있다. 첫 시트 하나에 첫 행 A열 업종, B열 전문용어, C열 출처(참고용)를 사용한다. 일반 .xlsx 파일 1MB 이하, 제목 제외 1,000행 이내만 지원한다. 업종을 선택하면 빈 업종 칸을 자동으로 채우고 다른 업종은 오류로 처리한다. 전체 업종을 선택하면 행별 업종이 필수다.

업로드 미리보기 후 확인해야 저장된다. 기존 단어와 파일 내 중복은 건너뛰며 신규 항목은 직접 등록으로 기록한다. 한글 1~12자 조건은 유지하며 누적 개수 제한은 없다. 오류 행이 있으면 전부 저장하지 않는다. 등록 직전에 재검증하고 같은 트랜잭션으로 이력을 기록한다. 파일은 메모리에서 처리한다. 로컬 환경에 requirements/local.txt의 openpyxl 및 defusedxml이 필요하다. tests/verify_term_review.py에서 임시 DB와 Chrome으로 확인한다.


### S01 통합 사전 페이징과 대용량 용어 처리

직접 등록, 승인, 엑셀 등록에 적용하던 업종별 24개 제한을 제거했다. 브라우저 개인 목록 24개와 엑셀 파일당 1,000행 제한은 별개다. 관리자 조회는 서버 MariaDB에서 10/20/50/100건씩 페이지를 구성한다. 이력도 페이징한다. 엑셀 다운로드는 모든 페이지의 필터 일치 항목을 담는다.

세션 시작 시 업종별 용어를 인덱싱한다. 인식 결과와 어미를 제외한 표기는 전체 사전으로 검사한다. Zipformer 가중치 힌트는 매번 500개 이내로 유지하며 처음 세 용어와 짧은 단어를 우선한다. 초과 시 재인식에서 첫 음절이 일치하는 후보를 우선 반영한다. 모든 용어에 매번 동일한 힌트가 부여되지는 않는다. tests/benchmark_term_volume.py는 로컬 합성 음성으로 인식, 재시도, 짧은 답변 합성 비용을 측정한다. 실제 마이크, 발화 종료 대기, 서버 답변 생성, 재생은 측정하지 않는다.

### S01 로컬 단계별 응답 시간 및 구간 합성

이 PC 인식 연습과 자체 음성 인식 개선 경로(/quality/mic)에서 측정한다. 종료 감지는 마지막 VAD 발화 뒤의 무음 프레임 길이(통상 560ms), 인식은 재시도를 포함한 로컬 처리 시간이다. 답변 요청은 기존 say API의 완성된 JSON을 받을 때까지 통신을 포함하며 인식 연습과 재질문에서는 생략한다. 현재 API는 생성 중인 LLM 토큰을 보내지 않는다.

답변을 받은 뒤 짧은 문구는 전체로 합성하고 긴 답변은 문장, 쉼표, 긴 구절의 공백을 기준으로 나눈다. 첫 구간을 재생하는 동안 다음 구간 한 개를 미리 합성한다. 구간 대기는 서버의 전송 일정 지연이며 실제로 들리는 무음 길이와 다르다. 브라우저 재생 시작은 B에서 AudioWorklet start, A에서 예약 시간 기준이다. 발화 감지 후 경과 시간에 무음 프레임을 더한 추정치로 스피커 출력이나 말소리 녹음 실측이 아니다. 첫 소리와 합성 총시간은 구분해야 한다. 로컬 실행 이력에는 원문 없이 회차별 측정값만 추가한다.

로컬 음성 환경에서 python -B scripts/quality_mic_voice.py 로 공개 고정 인사, 무응답 안내와 연습·재질문 문구를 미리 합성한다. 같은 내용과 모델 프로필인 경우 로컬 품질 DB 옆 s01-fixed 폴더의 8kHz PCM만 재사용한다. 개인화된 상담 답변을 캐시하지 않는다. 음성 프로필을 바꾸면 고정 음성도 다시 준비한다.

검증은 tests/verify_s01_sentences.py (구간 순서와 로컬 TTS), tests/verify_short_speech.py (합성 입력, 가상 마이크, 모의 상담 API, 브라우저 및 로컬 이력), tests/verify_term_review.py (통합 사전)로 진행한다.

### S01 이 PC · Qwen3 생성 중 재생 비교

- 8033 로컬 연습의 답변 모델에서 인식 결과 읽기, Qwen3 0.6B 생성 중 재생(qwen_live), 생성 후 재생(qwen_wait)을 선택한다. 바로가기는 /?mode=practice&model=qwen_live#s01 및 /?mode=practice&model=qwen_wait#s01 이다. 개발 서버와 8030의 기존 /api/callback-test/say는 완성형 JSON을 반환하므로 해당 경로에는 로컬 생성 스트리밍을 적용하지 않는다.
- 로컬 음성 환경에 llama-cpp-python 0.3.38 CPU wheel과 의존 패키지가 필요하다. 모델은 Hugging Face의 Qwen/Qwen3-0.6B-GGUF 중 Qwen3-0.6B-Q8_0.gguf 파일을 %LOCALAPPDATA%/Callharu/models/qwen3-0.6b/qwen.gguf 로 설치했다. 의존성이나 파일이 없으면 기존 인식 연습만 보인다. python -B scripts/quality_mic_voice.py 로 고정 인사를 준비할 수 있다.
- 인사 재생 중 해당 업종의 자료 일부를 미리 처리한다. 질문마다 직전 두 대화까지 참조한다. 소형 로컬 모델은 스트리밍 성능 검증용이다. 실제 가격, 영업, 예약 안내에 사용하기 전에 정확도를 별도로 검증해야 한다.
- 첫 토큰, 첫 합성 가능 문장 또는 쉼표 구절, 생성 완료는 답변 요청 시작부터 잰 값이다. 생성 중 재생에서는 합성과 생성이 겹치므로 합산하지 않는다. 전송된 소리는 8kHz PCM 20ms 프레임이다. 실행 이력에는 측정값만 보관한다.
- tests/verify_llm_stream.py는 정해진 합성 테스트 문항만 사용하고 비교 WAV는 docs/local-reports/s01-stream/ 아래에 만든다. tests/verify_short_speech.py는 모델 설치 시 브라우저와 가상 마이크로 두 모드를 함께 검증한다.

### S01 Qwen3-8B 및 GPT-4o mini 스트리밍 API

기존 /api/callback-test/say는 유지했다. 8030 로컬 앱에 POST /api/callback-test/say-stream을 추가했다. 기존 tester 로그인과 대화 id, model(sllm 또는 llm), text가 필요하다. 공급자 SSE의 실제 발화 텍스트만 NDJSON delta로 전송하고 끝나면 done을 보낸다. 오류를 받거나 종료 표식이 누락되면 대화 이력에 미완성 응답을 추가하지 않는다. 8033에서 8030 로그인과 스트리밍 지원을 확인한 뒤 자체 음성 인식 개선 선택 시 체크박스로 비교한다. 8030의 실제 공급자 연결은 별도 자격 증명이 필요하며 외부 전송과 비용이 발생한다. 개발 서버에는 배포하지 않았다.

8033의 이 PC 인식 연습에서 /?mode=practice&model=qwen8_live#s01 또는 qwen8_wait로 외부 호출 없이 비교한다. 로컬 파일은 %LOCALAPPDATA%/Callharu/models/qwen3-8b/qwen.gguf이며 Qwen/Qwen3-8B-GGUF의 Qwen3-8B-Q4_K_M.gguf다. 첫 준비에 수십 초가 걸릴 수 있다. 8B 전용 로컬 비교는 tests/verify_s01_8b.py, 가상 마이크는 tests/verify_short_speech.py --8b, 8030 API 호환 모의 응답은 tests/verify_s01_api_stream.py로 확인한다. GPT-4o mini의 실제 속도 및 정확도는 측정하지 않았다. 로컬 결과는 docs/local-reports/s01-stream/comparison.md에 있다.

### S01 적응형 재생 버퍼

8033에서 이 PC의 Qwen3 생성 중 재생(0.6B, 8B) 또는 로컬 8030의 스트리밍 API를 선택하면 적응형과 기존 즉시 재생을 선택할 수 있다. URL에 buffer=adaptive를 추가하면 적응형, buffer=direct를 추가하면 즉시 재생으로 시작한다. 단일 완료 답변, 인식 결과 읽기, 고정 안내, 답변 생성 후 재생은 기존 경로를 사용한다. 버퍼는 20ms PCM 프레임 속도나 음색을 바꾸지 않는다.

첫 구간의 생성 속도와 음성 길이로 다음 구간 대기를 추정한다. 첫 문장 생성이 길어지면 추가 대기의 상한을 600ms에서 200ms까지 줄인다. 다음 텍스트가 먼저 준비되면 대기를 해제한다. 재생 중 최대 두 구간까지 앞서 합성한다. 실행 이력에서 버퍼 준비 시간, 다음 구간 준비 지연 합계 및 최장 시간, B 방식의 AudioWorklet 버퍼 소진 후 재생 재개 횟수와 누적 시간을 확인한다. A 방식에는 Worklet 재생 중단 측정값이 없다.

로컬 환경에서 tests/capture_s01_buffer.py로 공개 예시의 Qwen3-8B 생성 시각과 실제 합성 PCM을 기록한 뒤 tests/verify_s01_buffer.py를 실행한다. 재현용 자료는 docs/local-reports/s01-stream/buffer/에 저장된다. tests/verify_short_speech.py로 실제 브라우저 저장 경로도 확인한다.

### S01 고정 안내와 짧은 첫 문장

로컬 8033에서 buffer=guide로 고정 안내 + 짧은 첫 문장을 선택한다. 이 PC의 Qwen3 0.6B와 8B 생성 중 재생, 로컬 8030의 스트리밍 API에서 선택한다. 개발 서버에는 적용하지 않았다. 로컬 8030은 변경한 callback.py를 실행해야 짧은 첫 문장 요청을 반영한다. GPT는 모의 API로만 검증했다.

- 성공적으로 인식한 질문에 미리 합성한 안내 두 개를 번갈아 재생하며 동시에 답변을 생성한다. 안내는 LLM 대화 기록에 넣지 않는다. 재질문에는 안내를 덧붙이지 않는다. 고정 파일이 없으면 첫 문장부터 재생한다. 파일 준비 명령은 로컬 음성 환경의 python -B scripts/quality_mic_voice.py 이다.
- 핵심부터 짧게 말하도록 요청하며 숫자와 단위는 합성할 때만 local_speech.spoken으로 풀어 읽는다. 첫 문장 길이는 강제로 자르지 않는다. 다음 문장은 재생 중에 미리 합성한다.
- 안내 시작은 발화 종료부터 브라우저 재생까지의 추정치다. 본답변 시작은 여기에 안내와 본답변의 첫 프레임 전송 시차를 더한다. 구간 대기 합계에는 안내 후 대기가 포함된다. 안내가 길면 빠른 모델의 본답변이 늦어질 수 있고 느린 모델에서는 안내 뒤에 공백이 생길 수 있다.
- 비교는 tests/verify_s01_guide.py 실행 후 tests/verify_s01_guide_browser.py 를 실행한다. 첫 질문용 안내와 공개 미용실 질문 3개를 사용한다. docs/local-reports/s01-stream/guide 아래에 측정값과 WAV를 저장한다. Chrome 재생은 첫 전송 지연 및 안내 후 대기를 재현한다. 사용자의 발화 종료 감지와 인식 시간은 이 비교에서 제외한다.

### S01 이 PC에서 의도별 답변 재생

- 로컬 주소는 http://127.0.0.1:8033/?mode=practice&model=qwen8_live&buffer=intent#s01 이다. 이 PC에서 Qwen3 생성 중 재생을 선택하면 기본으로 사용한다. 로컬 8030 및 개발 상담 API에는 이 분기를 적용하지 않는다.
- scripts/quality_mic_intent.py는 업종별 체험용 프롬프트 자료에서 고정 문구를 만든다. 자료 13개 업종 중 S01에서 선택 가능한 기존 9개 업종을 사용한다. 예를 들어 미용실에서 “여성 커트 얼마예요?”는 녹음만, “여성 커트 가격과 소요 시간 알려주세요”는 두 녹음을 이어서 재생한다. “염색 담당 디자이너가 누구예요?”는 기존 안내와 전체 질문을 사용한다. 질문 전체가 등록 패턴에 맞아야 하며, 날짜별 예약 가능 여부 등 변동 정보는 녹음으로 확정하지 않는다. 이전 대화에는 손님의 원래 질문과 실제 답변 전체가 남으며 일반 안내 문구는 넣지 않는다.
- 자료나 음성 프로필 변경 시 로컬 음성 환경에서 python -B scripts/quality_mic_voice.py 실행 후 8033을 재시작한다. 공개 가격 음성은 미리 한글로 읽고 SenseVoice 재인식 금액을 확인해 저장한다. 검증 실패나 파일 누락 시 고정 답변을 건너뛴다. 개인별 답변은 녹음해 두지 않는다.
- 실행 이력에서 고정 답변, 고정 답변 + 추가 설명, 일반 질문을 구분한다. 혼합 방식의 첫 재생은 이미 본답변이며 추가 설명 시작 추정은 그 뒤 LLM 답변이 나오는 시점이다. 의도별 재생에서는 일반 질문이나 추가 설명이 처음 필요할 때 Qwen을 불러온다.
- 경로와 이력은 tests/verify_s01_routes.py, 가상 마이크는 tests/verify_short_speech.py --intent 로 검증한다. 실제 Qwen3-8B 비교는 tests/verify_s01_intent.py 후 tests/verify_s01_guide_browser.py --intent 로 실행한다. docs/local-reports/s01-stream/intent 에 공개 예시 WAV와 재생 측정값을 남긴다.

### S01 업종별 고정 답변 관리

http://127.0.0.1:8033/?mode=practice&model=qwen8_live&buffer=intent#s01 에서 ‘고정 답변 관리’를 연다. 로컬 8033 전용이고 8030 로그인 없이 사용할 수 있다. 이 PC에서 로컬 센터에 접근 가능한 사용자는 편집할 수 있다. 공개 체험용 정보만 입력한다.

- 업종과 의도를 확인하고 새 질문 표현을 한 줄에 하나씩 입력한다. 직접 등록은 최소 한 표현이 필요하다. 기본 질문의 규칙은 유지된다. 고정 음성만 재생하거나 단일 질문에 한해 AI에게 맡길 추가 질문을 입력한다. 미리 듣기는 상담을 변경하지 않는다. 저장하면 금액 재인식 검증을 거친 녹음과 답변이 함께 바뀐다. 기본 항목은 삭제 후 원본으로 복원할 수 있다.
- 미용실과 네일아트의 기본 가격 및 시간, 영업시간 및 휴무일처럼 두 항목이 확정되면 AI를 호출하지 않는다. 개별 답변과 질문 표현, 재생 설정, 음성, 통계는 로컬 품질 DB의 fixed_answers와 fixed_counts에 보관한다. 질문 횟수와 첫 음성 전송 시간은 답변별로 누적하며 두 답변을 사용한 질문은 각각 집계한다. 통계에는 발화 감지, 인식, 브라우저 재생 준비가 포함되지 않는다.
- 관리 화면의 변경은 의도별 고정 답변에만 적용된다. 일반 AI 질문의 프롬프트 자료는 별도이다. 일반 질문의 첫 실행은 로컬 모델 로딩 시간이 추가될 수 있다. 개발 서버나 외부 API는 사용하지 않는다.
- scripts/quality_mic_voice.py 실행으로 기본 음성을 준비한다. tests/verify_fixed_admin.py는 임시 DB와 Chrome으로 관리 화면을 검사한다. tests/verify_s01_routes.py와 tests/verify_short_speech.py --intent는 대화 경로와 마이크를 검사한다. tests/verify_s01_intent.py --fixed 후 tests/verify_s01_guide_browser.py --fixed 로 기존 의도별 첫 답변 + Qwen과 비교한다. docs/local-reports/s01-stream/fixed/comparison.md 참조.

### S01 적중률 분석 및 미등록 질문 검토

이 PC · 의도별 재생 모드의 ‘고정 답변 관리’ 안에서 ‘적중률 분석’과 ‘미등록 질문’을 연다. 앱은 127.0.0.1:8033에서만 실행한다. 별도 서버 로그인은 필요하지 않다.

- 적중률은 인식된 질문 중 고정 음성을 선택한 비율이다. 고정 음성만 재생하거나 AI 설명을 추가하면 적중으로 센다. 두 녹음을 재생해도 질문은 한 건이다. 미등록과 사용 불가(삭제한 기본 항목, 파일 누락)는 분모에 포함된다. 인식 실패 재질문과 첫 인사는 제외한다. 실제 재생 완료나 답변의 정오와는 별도 지표다. fixed_daily에 PC 날짜별로 합산하고 오늘, 최근 7일, 30일, 전체를 표시한다. 이전 버전의 답변별 횟수는 복합 질문 중복과 미등록 질문 누락 때문에 소급하지 않는다.
- ‘미등록 질문 자동 수집’은 기본 켜짐이며 브라우저에 선택을 기억한다. 끄면 건수만 남긴다. 활성화하면 일부 개인정보 패턴과 인사말을 제외한 미등록 질문 텍스트를 로컬 fixed_questions에 보관한다. 자동 필터는 완전하지 않으니 민감정보를 말하지 않는다. 동일 업종에서 띄어쓰기, 커트와 컷 표기, 일부 문장 부호의 차이는 같은 질문으로 묶는다. 검토 대기는 기간 필터와 무관한 현재 건수다.
- 검토는 기존 admin 세션 또는 이 PC의 %LOCALAPPDATA%/Callharu/quality/s01-review-key.txt 안에 자동 생성한 코드로 연다. 코드를 외부로 보내지 않는다. 창을 닫으면 브라우저에 입력한 코드를 비운다. 로컬 코드 파일에 접근할 수 있는 사용자도 검토할 수 있다. 기존 고정 답변 편집 화면은 종전처럼 로컬 사용자에게 열려 있다.
- 검토 후 새 답변을 저장하거나 기존 답변의 질문 표현에 추가한다. 등록된 표현은 일반 고정 답변 관리 화면에 표시된다. 음성 준비에 실패하면 대기 상태가 유지된다. 제외는 이후 수집을 막고 검토 복귀가 가능하다. 기록 삭제는 수집 기록만 지운다. 등록한 표현까지 삭제하려면 해당 고정 답변도 수정한다.
- tests/verify_fixed_review.py, tests/verify_fixed_admin.py, tests/verify_s01_routes.py, tests/verify_short_speech.py --intent 를 임시 DB에서 검증했다. docs/local-reports/s01-stream/fixed-review의 화면은 검증용 데이터다.
