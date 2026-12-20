# Answerly

한국어 AI 전화 상담 실험실입니다. 기존 화면 및 문서에서는 CallGuard AI Lab과 DP Call이라는 이름도 사용합니다.

- [AI 엔진 비교 및 상담 테스트](docs/COMPARE.md) · [정책 알림](docs/POLICY_NOTIFICATIONS.md) · [녹음 학습](docs/BATCH_LEARNING.md) · [전화 수신 구성](docs/INBOUND.md)
- [주차장 모의 통화](docs/PARKING-LIVE.md) · [소음 평가](docs/PARKING_NOISE.md) · [서비스 설계도](docs/CallGuard-AI-Illustrated.pdf)

Windows에서 Python 3.11 가상환경과 로컬 모델을 준비한 뒤 `scripts\start-compare.cmd`를 실행하고 [상담 실험실](http://127.0.0.1:8017/)을 엽니다. 로컬 통화 서버는 8016 포트를 사용합니다. 아래 미용실 예약 데모는 별도 실행 경로입니다.

계정, 정책 DB, 발송 설정, API 키, 통화 이력과 녹음, 모델 가중치는 로컬에서 관리합니다. 새 환경에서는 관리자와 프로젝트를 설정해야 합니다. 기본 비교 예시인 `parking-four.json`은 가상 주차장 문의를 합성 음성으로 시뮬레이션한 자료입니다.

## 폴더 구성

| 폴더 | 내용 |
|---|---|
| `admin/` | 관리 화면, 정책, 통화 이력, 전화 수신 (8017, `admin.phone_server`). 포털도 이 프로그램이 함께 서비스 |
| `portal/` | 고객 포털의 서버 코드와 화면: `/portal`, `/app`, `/leads`, `/api` |
| `shared/` | 둘이 함께 쓰는 것: DB 연결(`sqlstore`), 음성, 모델 준비 |
| `labs/` | 예약 데모, 주차 모의 통화, 캠페인, 벤치마크 등 실험용 |
| `tests/` | 테스트 (`python -B -m unittest`, 한 모듈은 `-m unittest tests.test_meter`) |
| `scripts/` | Windows 실행 파일(`.cmd`, `.ps1`)과 실행 보조 스크립트 |
| `infra/` | 서버 배포: 컨테이너 구성, 설치, nginx |
| `docs/` | 문서와 설계 자료 |

명령은 모두 저장소 최상위 폴더에서 실행합니다. 모듈은 `python -m admin.service_codes list`처럼 폴더 이름을 붙여 실행합니다.

---

# DP Call · 온결 헤어 전화 예약 데모

브라우저의 마이크로 가상의 1인 미용실에 한국어로 예약하는 로컬 데모입니다. 전화번호나 API 키 없이 실행됩니다. 예약 데이터는 이 폴더의 `data/bookings.sqlite`에 저장됩니다.

## Windows에서 실행

1. Python 3.11이 설치된 PC에서 `scripts\start-demo.cmd`를 실행합니다.
2. 터미널에 `Uvicorn running`이 표시되면 Chrome 또는 Edge에서 [http://127.0.0.1:8000](http://127.0.0.1:8000)을 엽니다.
3. **음성 통화 시작**을 누르고 이 사이트의 마이크 접근을 허용합니다. 스피커 소리가 마이크로 섞이는 환경에서는 이어폰을 사용하세요.

사무실 PC처럼 기존 `.venv`가 다른 PC에서 복사되어 실행되지 않는 환경에서는 `scripts\start-office-demo.cmd`를 실행하세요. 이 스크립트는 별도 `.venv-office` 환경을 만들고 `http://127.0.0.1:8001`에서 시작하므로, 다른 로컬 프로젝트의 기본 8000번 포트와 충돌하지 않습니다.

처음 실행할 때만 Python 패키지와 음성·약관 상담 모델을 내려받습니다. 약관 상담 모델은 약 1.2GB가 추가됩니다. 모델이 준비된 뒤 음성 입출력과 예약 처리는 로컬에서 이뤄집니다. 화면의 **텍스트로 체험** 버튼도 같은 예약 로직을 사용합니다.

수동 실행 방법입니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:HF_HUB_DISABLE_XET = '1'
$env:HF_HUB_DOWNLOAD_TIMEOUT = '60'
.\.venv\Scripts\python.exe -B -m shared.setup_models
.\.venv\Scripts\python.exe -B -m shared.setup_policy
.\.venv\Scripts\python.exe -B -m uvicorn labs.app:app --host 127.0.0.1 --port 8000
```

## 통화해 보기

### 네이버 음성 API 비교

네이버 클라우드에서 CLOVA Voice 애플리케이션의 Client ID와 Client Secret, CLOVA Speech 장문 인식 Basic 도메인의 Secret Key를 발급받습니다. PowerShell에서 아래 환경 변수를 설정하고 같은 창에서 `scripts\start-office-demo.cmd`를 실행하세요. 실제 키는 채팅이나 파일에 기록하지 마세요.

```powershell
$env:NAVER_CLOVA_CLIENT_ID = '발급받은 Client ID'
$env:NAVER_CLOVA_CLIENT_SECRET = '발급받은 Client Secret'
$env:NAVER_CLOVA_SPEECH_SECRET = '발급받은 Speech 도메인 Secret Key'
.\start-office-demo.cmd
```

설정의 음성 메뉴에서 인식과 합성을 각각 선택합니다. 인증키 설정은 연결 성공을 의미하지 않습니다. TTS는 미리 듣기 성공, STT는 실제 음성 인식 성공 시 연결 확인으로 표시합니다. 네이버 선택 시 음성과 답변 텍스트가 각각 네이버로 전송되고 비용이 발생합니다. 테스트 로그 기록을 켜면 같은 발화의 Zipformer와 네이버 인식 결과 및 시간을 볼 수 있습니다. 정확도는 정답 문장과 직접 비교해야 하며 로그만으로 정확도 점수가 자동 계산되지는 않습니다. 네이버 인식은 로컬 VAD와 Zipformer를 함께 실행하므로 순수 네이버 단독 처리량 벤치마크는 아닙니다.

1. “내일 오후 세 시에 커트 예약이 되나요?”
2. 봇이 첫 번째 시간을 안내할 때 “아, 모레로 바꿔 주세요.”
3. 바뀐 시간을 확인하고 “네, 예약해 주세요.”
4. **테스트 예약 내역**에 모레 오후 세 시 한 건이 표시되는지 확인합니다. 페이지를 새로고침한 뒤에도 같은 예약이 표시됩니다.

시간대는 한국 시간이며 매일 오전 열 시부터 오후 여섯 시까지 정각 단위로 커트 예약을 받습니다. 이미 저장된 시간이면 데모가 다른 시간을 제안합니다. 날짜와 시간은 “내일 오후 세 시”, “다음 주 토요일 오전 열한 시”, “12월 20일 오후 두 시”처럼 말할 수 있습니다. 이 데모는 한국어 예약 표현과 영업시간·가격 문의를 위한 규칙 기반 대화입니다. 짧게 끊어 말하면 발화가 여러 턴으로 나뉠 수 있습니다.

## 여행약관 상담

**여행약관 상담**을 선택하고 음성 또는 텍스트로 질문하세요. 첨부한 여행아놀자 국내여행약관(2021년 3월 1일 시행)을 로컬에 등록했습니다. 약관 본문과 부속 표를 실제 PDF 페이지에 연결해 색인합니다. 한국어 어휘와 다국어 문장 임베딩으로 관련 부분을 찾고, Qwen3 1.7B가 관련된 짧은 발췌문만 받아 한국어로 답합니다. 답변 모델은 근거 번호를 고르고, 화면에 표시하는 PDF 페이지와 원문은 서버가 연결합니다. 여행자 사유 취소처럼 조건이 명시되고 표에서 직접 확인되는 경우에는 PDF의 해당 행을 읽어 답합니다. 답변 아래에서 원문을 펼치거나 PDF의 해당 페이지를 열 수 있습니다.

PDF는 \`data/NOL_국내여행약관.pdf\`에 두고 로컬 브라우저에만 제공하며 Git 배포에 포함되지 않습니다. 검색 결과와 PDF 링크가 같은 판본을 가리키도록 등록 파일의 해시를 확인합니다. 로컬 CPU에서 검색과 답변을 실행하므로 답변이 1.2초 이상 걸리면 통화 중 짧은 확인 안내를 먼저 재생합니다. 같은 질문과 문맥으로 요청하면 메모리에 남은 생성 결과를 재사용합니다. 특정 상품의 예약 정보, 특약, 실제 환급액은 조회하지 않습니다.

## 여행 상담 음성 인식 비교

여행약관 모드에서 음성으로 질문한 뒤 통화 내용의 **음성 인식 비교**를 펼치면, Zipformer와 Whisper의 원문을 확인할 수 있습니다. 말풍선에는 최종 문장이 표시됩니다. 여행약관에서는 Zipformer의 BPE 어휘를 이용해 여행 용어 힌트를 적용합니다. ‘여행장금’처럼 지불 문맥에서 오인식 가능성이 높은 경우에는 같은 Zipformer로 탐색 폭을 넓혀 확인합니다. 나머지 문장이 일치하고 목표 용어가 바로잡힌 경우만 채택합니다. 미용실 예약의 첫 번째 인식기는 기존 설정을 사용합니다. ‘여행 잔금’처럼 맥락이 명확한 발화는 첫 결과를 쓰고, 애매한 발화는 후보 용어를 힌트로 다시 받아씁니다. 일부 오인식 표기는 지불 또는 기상 문맥이 확인될 때만 보정합니다. 금액이 서로 다르거나 ‘폭설’ 여부가 불명확하면 다시 묻습니다. 이 비교 내용은 현재 브라우저의 통화 화면에 표시되며 원음이나 진단 문장을 파일로 저장하지 않습니다.

같은 합성 음성으로 기존 방식, 빔 탐색만 켠 방식, 여행 용어 힌트, 필요한 경우에만 Zipformer를 다시 실행하는 방식을 비교하려면 프로젝트 폴더에서 다음을 실행하세요.

    .\.venv\Scripts\python.exe -B -m labs.benchmark_zipformer --runs 2 --pipeline

여기서 측정하는 시간은 음성 프레임을 실시간 대기 없이 재생해 인식 결과를 얻는 데 걸린 시간입니다. 통화에서 말이 끝날 때까지 기다리는 시간과 답변 생성은 포함하지 않습니다. pipeline 옵션을 켜면 한 발화에 대해 Whisper 사용 여부와 STT 처리 시간도 별도로 비교합니다.


## 레퍼런스 음색

프로젝트 폴더에 \`reference_voice.mp3\`를 두고 서버를 재시작하면, OpenVoice V2가 미용실 예약과 여행약관 상담의 출력 음색을 로컬에서 변환합니다. 필요한 공개 모델 파일만 다운로드하며, 녹음은 이 PC에서 읽습니다. 생성한 샘플은 \`data/reference_voice_preview.wav\`입니다. \`/api/status\`의 \`voice_profile\` 값이 \`reference\`이면 적용된 상태입니다. 레퍼런스가 없는 경우 기본 음색을 사용합니다.

수동 설치로 실행 중이라면 먼저 \`.\.venv\Scripts\python.exe -B -m shared.reference_voice\`를 한 번 실행해 음색 변환 모델을 설치하세요.

## 구현

- AudioWorklet이 마이크 음성을 16kHz PCM으로 변환해 WebSocket으로 20ms 단위로 전송합니다. 서버는 WebRTC VAD와 sherpa-onnx 한국어 스트리밍 Zipformer로 발화를 인식합니다. 안내 중에는 예약 관련 발화가 감지됐을 때 재생을 중단합니다. 예약에 필요한 표현이 받아써지지 않으면 로컬 Faster Whisper로 해당 발화를 한 번 더 인식합니다.
- Supertonic이 안내 문장을 한국어 음성으로 합성합니다. 마이크 원음과 전체 통화 녹음은 파일로 저장하지 않습니다.
- 서버가 시간 제안을 한 뒤 명시적 확인을 받아 SQLite에 저장합니다. 날짜가 정정되면 새 제안을 만들고, 동시 요청에도 같은 시간은 한 건만 저장됩니다.
- 데모 서버는 기본적으로 루프백 주소에만 바인딩됩니다. 실제 전화 연결과 여러 매장 운영 기능은 이 데모의 범위 밖입니다.

## 설정과 문서별 상담

- **설정 → 문서 관리**에서 텍스트가 포함된 PDF를 20MB까지 올리고 상담에 사용할 문서를 선택합니다. 브라우저가 마지막 선택을 기억하고, 진행 중인 통화는 시작할 때 고른 문서를 계속 사용합니다. 테스트 예약 기능은 미용실 모드에서 사용할 수 있습니다.
- **문서별 사전**에서 개념, 관계, 동의어를 추가하거나 수정합니다. 저장한 사전은 해당 문서에 보관됩니다. 수정한 용어는 검색과 Zipformer 힌트에 반영되고, 새로 입력한 관계는 검색 보조에 쓰입니다. 답변 근거 링크는 선택한 PDF의 실제 페이지를 엽니다.
- **음성 · 모델**에서 음색과 말하기 속도를 조절하고 같은 예문으로 미리 들어볼 수 있습니다. 각 모델의 역할도 이 화면에서 확인할 수 있습니다.
- 새 PDF와 사전은 기본적으로 `data/documents`에 로컬로 보관됩니다. 검증용 서버는 `CALLBOT_DOCUMENTS`를 별도 폴더로 지정하고 두 PDF 비교를 실행할 수 있습니다.

    .\.venv\Scripts\python.exe -B -m tests.test_document_settings_live --port 8768

## 약관 용어와 첫 음성 답변

등록한 NOL 약관을 서버가 열 때 개념과 관계를 PDF 페이지에 연결합니다. 제목과 본문에서 확인한 개념에 한국어 동의어와 문서에 명시된 약칭을 붙이고, 관련 용어 일부를 여행 모드 Zipformer에 낮은 가중치로 제공합니다. `/api/policy/ontology`에서 추출 결과를 확인할 수 있습니다.

납부 기한처럼 원문에서 조건을 확인할 수 있으면 서버가 근거와 답변을 직접 구성합니다. 다른 질문은 Qwen이 근거 번호가 붙은 문장을 순서대로 생성합니다. 서버가 인용 번호와 원문 어휘·수치를 대조한 문장부터 음성으로 만들고, 확인 안내의 재생 시간은 실제 답변과 따로 기록합니다.

같은 한국어 합성 음성을 기존 방식과 새 방식에 20ms씩 보낸 뒤 핵심 용어, Whisper 호출 여부, 발화 마지막 유성 프레임부터 첫 본답변 오디오가 전송될 때까지를 비교할 수 있습니다.

    .\.venv\Scripts\python.exe -B -m labs.benchmark_policy_voice

## 검증

```powershell
.\.venv\Scripts\python.exe -B -m unittest -v
```

합성한 한국어 음성을 실시간 WebSocket으로 보내는 통합 테스트는 별도의 빈 데이터베이스의 서버에서 실행합니다. 한 PowerShell 창에서 다음 명령으로 서버를 띄웁니다.

```powershell
$env:CALLBOT_DB = Join-Path ([System.IO.Path]::GetTempPath()) ("nolrun-" + [guid]::NewGuid() + ".sqlite")
.\.venv\Scripts\python.exe -B -m uvicorn labs.app:app --host 127.0.0.1 --port 8765
```

다른 PowerShell 창에서 통합 테스트를 실행합니다.

```powershell
.\.venv\Scripts\python.exe -B -m tests.test_voice_live
```

## 라이선스

애플리케이션 코드는 [MIT](LICENSE)입니다. 음성 모델은 별도로 내려받습니다. [Zipformer 원본 가중치](https://huggingface.co/johnBamma/icefall-asr-ksponspeech-pruned-transducer-stateless7-streaming-2024-06-12)는 Apache-2.0으로 표시되어 있으며, [Supertonic 3 모델 가중치](https://huggingface.co/supertone-oss-archive/supertonic-3/blob/main/LICENSE)는 OpenRAIL-M입니다.

