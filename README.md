# Callharu

## Windows 빠른 시작

처음 설치할 때는 [새 PC 설정](docs/guides/windows-new-pc.md)을 따르세요. 설치 후에는 탐색기에서 [cmd 폴더](cmd/)를 열고 필요한 파일을 더블클릭합니다.

| 실행 파일 | 용도 |
|---|---|
| [Callharu-Start.cmd](cmd/Callharu-Start.cmd) | [개발 포털](http://127.0.0.1:8030/app) 시작 |
| [Callharu-Stop.cmd](cmd/Callharu-Stop.cmd) | 8030 포털 종료 |
| [Callharu-DEV.cmd](cmd/Callharu-DEV.cmd) | SSH로 개발 포털 연결 |
| [Callharu-Quality.cmd](cmd/Callharu-Quality.cmd) | 개발 MariaDB 터널 확인 후 [품질관리 센터](http://127.0.0.1:8033/) 열기 |
| [Callharu-Mockup.cmd](cmd/Callharu-Mockup.cmd) | [고객·점주 목업](http://127.0.0.1:8043/) 실행 |
| [Callharu-Models.cmd](cmd/Callharu-Models.cmd) | 개발 포털의 모델 연결 확인 및 재연결 |
| [Callharu-Install-Model-API.cmd](cmd/Callharu-Install-Model-API.cmd) | 서버 모델 API 설치가 필요할 때만 실행 |

품질센터와 목업은 각각 실행한 창에서 Ctrl+C로 종료합니다. 품질센터는 개발 DB를 공유하므로 저장한 자료가 개발 서버에도 보입니다.

[사용 안내](docs/guides/) · [개발 문서](docs/development/) · [배포 문서](docs/deployment/) · [모델 자료](docs/models/) · [인수인계](docs/handoff/CODEX_HANDOFF.md)

## 주소와 폴더

저장소는 하나이고, 운영과 개발은 같은 소스를 씁니다. 주소마다 맡는 폴더가 정해져 있습니다.

| 역할 | 개발 주소 | 운영 주소 | 폴더 |
|---|---|---|---|
| 홈페이지 | `dev.callharu.kr` | `callharu.kr` | `home/` |
| 일반 고객 TALK | `talk-dev.callharu.kr` | `talk.callharu.kr` (예정) | `talk/` |
| 점주 화면 | `dev.callharu.kr` (홈페이지와 같은 주소) | `callharu.kr` | `app/` |
| 관리자 화면 | `admin-dev.callharu.kr` | `admin.callharu.kr` | `admin/` |
| 전화 연결 | `tel-dev.callharu.kr` | `tel.callharu.kr` | `phone/` |

[개발 TALK](https://talk-dev.callharu.kr/)는 [AI 전화 등록과 가상 점포 답변 테스트](docs/development/INBOUND.md)를 지원합니다. [로컬 목업](talk/index.html)은 오프라인에서 체험할 수 있습니다. 홈페이지, 고객 화면, 관리자, 전화와 TALK 전화 API는 `service/main.py`에서 주소별로 구분합니다([주소 나누기](docs/callharu-domain/stage3-host-split.md)).

새 컴퓨터에서는 [Windows 설치·실행 및 7개 주소 점검 안내](docs/guides/windows-new-pc.md)를 먼저 확인하세요.

Windows에서 `cmd/Callharu-Start.cmd`를 실행합니다. [고객 앱](http://127.0.0.1:8030/app), [통합 관리자](http://127.0.0.1:8030/admin), [사전 신청 관리](http://127.0.0.1:8030/leads)는 로컬과 개발망 모두 독립 MariaDB `callharu_dev`를 사용합니다. 개발 계정으로 다시 로그인하세요.

직접 실행하려면 등록된 SSH 키와 검증한 호스트 키, 개발 전용 DB·예약·음성 키가 필요합니다. [개발 DB 및 모델 연결](docs/development/development-mariadb.md)과 [통합 관리자 안내](docs/development/dev-unified-admin.md)를 참고하세요. [서버 식별 정보](http://127.0.0.1:8030/__home)에서 `MariaDB callharu_dev`, [음성 모델 상태](http://127.0.0.1:8030/__models)에서 `private`를 확인합니다.

- [실행 안내](docs/guides/Callharu-사용방법.txt)와 [상태 페이지](http://127.0.0.1:8030/__home)를 참고하세요.
- Windows 개발 환경을 다시 만들 때는 다음 명령을 실행하세요.

    uv venv .venv --python 3.11
    uv pip install --python .venv\Scripts\python.exe -r requirements/local.txt
    .venv\Scripts\python.exe -B tests\verify_shared_dev.py

## 서버 개발

서버 Docker 빌드는 requirements/server.txt를 사용합니다. 서버 모델은 infra/compose.yaml의 마운트 경로에서 관리합니다. PC에서 수정한 포털과 AI 코드는 서버에 배포한 뒤 운영 화면에 반영됩니다.

## 폴더 구성

[현재 소스 위치와 변경 기준](docs/callharu-source-layout/README.md) · [품질관리 실행 방법](quality/README.md)

| 폴더 | 내용 |
|---|---|
| `home/` | 홈페이지 화면(`/`, `/features`, `/demo`, `/faq`)과 그것을 여는 코드(`home/pages.py`) |
| `app/` | 점주 화면과 서버 코드: `/app`, `/login`, `/leads`, `/api` |
| `admin/` | 관리자 화면과 그 화면이 다루는 정책·통화 이력·통화 중 판단·음성 코드 |
| `phone/` | 전화 연결: KAT 전화 받기(`/phone/stream`), 서비스 코드, 상담원 연결, 통화 시각 기록 |
| `talk/` | 일반 고객의 검색, 예약, AI 채팅·음성·전화와 다국어 도움말 |
| `core/` | 점포, 검색, 상담, 예약, 통화, 정책, 사용량에 관한 공통 업무 |
| `voice/` | 음성 인식, 합성, 발화 감지, 스트리밍, 언어와 음성 공급자 |
| `quality/` | 독립 품질관리 도구와 S01~S06 평가 |
| `api/v1/` | 향후 외부 연동용 경로 설계 |
| `service/` | 홈페이지, 점주, 관리자, 전화를 한 프로그램으로 묶어 시작하는 파일 (`service.main`, 8017) |
| `shared/` | 공통 DB 연결, 인증, 주소 설정과 모델 준비 |
| `labs/` | 예약 데모, 주차 모의 통화, 캠페인, 벤치마크 등 실험용 |
| `tests/` | 서버 테스트 (`python -B -m unittest`, 한 모듈은 `-m unittest tests.test_meter`) |
| `scripts/` | [실행, 배포, 설치, 유지보수 및 진단 도구](scripts/README.md) |
| `cmd/` | Windows 더블클릭 실행 파일 |
| `config/` | [문자 발송 설정 예제](config/env.sms.example) |
| `requirements/` | [로컬](requirements/local.txt), [로컬 검색](requirements/local-search.txt), [서버](requirements/server.txt) Python 패키지 |
| `infra/` | 서버 배포: 컨테이너 구성, 설치, nginx |
| `docs/` | 문서와 설계 자료 |

아래는 서비스 화면이 아닌 보조 폴더입니다.

| 폴더 | 내용 |
|---|---|
| `shared/assets/` | 공용 글꼴, 아이콘, 로고. 브라우저 통화 실험 화면은 `labs/browser/`에서 관리합니다 |
| `labs/mockup/` | 예시 데이터로 점주 앱과 관리자 화면을 확인하는 목업 (`python -B labs/mockup/server.py`) |
| `measure/` | 통화 응답 속도 측정 도구 |
| `outputs/` | 예전에 만든 산출물(엑셀, 문서). 코드가 쓰지 않습니다 |
| `.home/` | 개발 PC 전용 실행 보조 파일 |

[이전 실험 환경 기록](docs/guides/legacy-lab.md)

## 라이선스

애플리케이션 코드는 [MIT](LICENSE)입니다. 음성 모델은 별도로 내려받습니다. [Zipformer 원본 가중치](https://huggingface.co/johnBamma/icefall-asr-ksponspeech-pruned-transducer-stateless7-streaming-2024-06-12)는 Apache-2.0으로 표시되어 있으며, [Supertonic 3 모델 가중치](https://huggingface.co/supertone-oss-archive/supertonic-3/blob/main/LICENSE)는 OpenRAIL-M입니다.
