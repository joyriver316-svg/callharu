# Answerly

새 컴퓨터에서는 [Windows 설치·실행 및 7개 주소 점검 안내](docs/windows-new-pc.md)를 먼저 확인하세요.

Windows에서 Answerly-start.cmd를 실행해 [고객 앱](http://127.0.0.1:8030/app)이나 [통합 관리자](http://127.0.0.1:8030/admin)를 엽니다. 로컬과 서버의 개발 앱은 전용 MariaDB answerly_dev의 portal_ 및 admin_ 테이블을 공유합니다. 관리자 로그인은 [사전 신청 관리](http://127.0.0.1:8030/leads)에도 적용됩니다.

로컬 실행에는 등록된 SSH 키, .home/answerly_known_hosts, .home/remote-dev.key, .home/booking-sqlite.key가 필요합니다. 터널은 127.0.0.1:33309를 서버 내부 127.0.0.1:33307에 연결합니다. 터널이나 DB를 사용할 수 없으면 개발 앱의 DB 작업이 중단됩니다. 운영 DB와 기존 SQLite 파일로 자동 전환하지 않습니다. [개발 DB 운영 안내](docs/development-mariadb.md)를 참고하세요.

개발망 앱은 전용 음성 컨테이너를 통해 음성 인식·합성, 답변 생성, 의미 검색을 처리합니다. PC에서는 기존 서버 연결을 사용합니다. 개인 상담은 개발 DB의 문서와 규정에서 답변을 찾습니다. 등록된 SSH 키와 검증된 호스트 키 파일 `.home/answerly_known_hosts`가 있으면 포털을 시작할 때 서버 모델에 자동으로 연결합니다. 끊긴 뒤에는 `Answerly-Models.cmd`를 실행하고 8030 화면을 새로고침하세요. 20분 동안 모델을 사용하지 않으면 SSH 작업이 종료됩니다. 같은 명령으로 다시 연결할 수 있습니다.

HTTPS로 상시 연결하려면 개인 상담용 모델 API를 `Answerly-Install-Model-API.cmd`로 설치합니다. 이 작업은 서버에 격리된 모델 컨테이너를 추가하고 Nginx의 `/ai-dev/` 경로를 설정한 뒤 설정 검사와 reload를 수행합니다. 배포 후에는 8030이 서명된 HTTPS 요청으로 연결합니다. 서버와 PC의 시각 차이는 120초 이내여야 합니다. `.home/model-api.key`는 공유하지 마세요. [모델 상태](http://127.0.0.1:8030/__models)에서 연결을 확인하세요. 연결 전에는 자료 검색만 사용합니다.

- [실행 안내](Answerly-사용방법.txt)와 [상태 페이지](http://127.0.0.1:8030/__home)를 참고하세요.
- Windows 개발 환경을 다시 만들 때는 다음 명령을 실행하세요.

    uv venv .venv --python 3.11
    uv pip install --python .venv\Scripts\python.exe -r requirements.txt
    .venv\Scripts\python.exe -B scripts\check_dev_login.py

## 서버 개발

서버 Docker 빌드는 requirements-server.txt를 사용합니다. 서버 모델은 infra/compose.yaml의 마운트 경로에서 관리합니다. PC에서 수정한 포털과 AI 코드는 서버에 배포한 뒤 운영 화면에 반영됩니다.

## 폴더 구성

| 폴더 | 내용 |
|---|---|
| `admin/` | 관리 화면, 정책, 통화 이력, 전화 수신 (8017, `admin.phone_server`). 포털도 이 프로그램이 함께 서비스 |
| `portal/` | 고객 포털의 서버 코드와 화면: `/portal`, `/app`, `/leads`, `/api` |
| `shared/` | 둘이 함께 쓰는 것: DB 연결(`sqlstore`), 음성, 모델 준비 |
| `labs/` | 예약 데모, 주차 모의 통화, 캠페인, 벤치마크 등 실험용 |
| `tests/` | 서버 테스트 (`python -B -m unittest`, 한 모듈은 `-m unittest tests.test_meter`) |
| `scripts/` | Windows 실행 파일(`.cmd`, `.ps1`)과 실행 보조 스크립트 |
| `infra/` | 서버 배포: 컨테이너 구성, 설치, nginx |
| `docs/` | 문서와 설계 자료 |

[이전 실험 환경 기록](docs/legacy-lab.md)

## 라이선스

애플리케이션 코드는 [MIT](LICENSE)입니다. 음성 모델은 별도로 내려받습니다. [Zipformer 원본 가중치](https://huggingface.co/johnBamma/icefall-asr-ksponspeech-pruned-transducer-stateless7-streaming-2024-06-12)는 Apache-2.0으로 표시되어 있으며, [Supertonic 3 모델 가중치](https://huggingface.co/supertone-oss-archive/supertonic-3/blob/main/LICENSE)는 OpenRAIL-M입니다.
