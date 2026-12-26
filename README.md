# Callharu

새 컴퓨터에서는 [Windows 설치·실행 및 7개 주소 점검 안내](docs/windows-new-pc.md)를 먼저 확인하세요.

Windows에서 `Callharu-start.cmd`를 실행합니다. [고객 앱](http://127.0.0.1:8030/app), [통합 관리자](http://127.0.0.1:8030/admin), [사전 신청 관리](http://127.0.0.1:8030/leads)는 로컬과 개발망 모두 독립 MariaDB `callharu_dev`를 사용합니다. 개발 계정으로 다시 로그인하세요.

직접 실행하려면 등록된 SSH 키와 검증한 호스트 키, 개발 전용 DB·예약·음성 키가 필요합니다. [개발 DB 및 모델 연결](docs/development-mariadb.md)과 [통합 관리자 안내](docs/dev-unified-admin.md)를 참고하세요. [서버 식별 정보](http://127.0.0.1:8030/__home)에서 `MariaDB callharu_dev`, [음성 모델 상태](http://127.0.0.1:8030/__models)에서 `private`를 확인합니다.

- [실행 안내](Callharu-사용방법.txt)와 [상태 페이지](http://127.0.0.1:8030/__home)를 참고하세요.
- Windows 개발 환경을 다시 만들 때는 다음 명령을 실행하세요.

    uv venv .venv --python 3.11
    uv pip install --python .venv\Scripts\python.exe -r requirements.txt
    .venv\Scripts\python.exe -B tests\verify_shared_dev.py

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
