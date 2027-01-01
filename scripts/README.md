# Callharu 실행 및 관리 도구

저장소 루트에서 실행한다. Windows 기본 시작과 종료는 기존 `cmd/Callharu-Start.cmd`와 `cmd/Callharu-Stop.cmd`를 사용한다.

| 폴더 | 용도 | 대표 파일 |
|---|---|---|
| `start/` | 관리자 접속, 데모 및 시작 명령 | `Open-Callharu-Admin.cmd`, `start_dev_admin.ps1` |
| `start/local/` | 로컬 포털, DB 연결, 모델 연결과 상담 모듈 | `local_portal.py`, `dev_tunnel.py`, `model_link.py` |
| `deploy/` | 배포 패키지 생성과 개발 서버 배포 | `package_private_dev.py`, `deploy_private_app.py` |
| `setup/` | 서버, HTTPS 및 초기 개발 환경 설치 | `Setup-Callharu-Server.cmd` |
| `maintenance/` | MariaDB 연결 확인 | `check_mariadb.py` |
| `diagnostics/` | 상태 점검, API 검사와 성능 측정 | `check_dev_login.py`, `api_test.py`, `bench_siliconflow.py` |

`local_mic.py`와 `local_voice_diagnosis.py`는 기존 [품질관리](../quality/README.md) 시작 명령을 유지한다. 실제 평가 코드는 `quality/`에 있다.
점주 목업은 `python -B labs/mockup/server.py 8042`로 실행한 뒤 [로컬 점주 화면](http://127.0.0.1:8042/app)을 연다.
일반 고객용 [TALK](../talk/index.html)는 브라우저에서 바로 열 수 있다.

### 고객과 점주 화면 전환 체험

저장소 루트에서 `python -B labs/mockup/server.py --preview`를 실행하고 [목업 시작 화면](http://127.0.0.1:8043/)을 연다. Windows에서는 [cmd/Callharu-Mockup.cmd](../cmd/Callharu-Mockup.cmd)로도 실행할 수 있다. 기존 점주 로그인 목업과 별도 포트를 사용한다.

- [처음부터 체험](http://127.0.0.1:8043/first)은 이 브라우저의 목업 계정 연결 및 시작 화면 설정을 지우고 [TALK](http://127.0.0.1:8043/talk/)를 연다. 우측 상단 **사장님**에서 **가입 전 체험하기**와 **사장님 로그인** 중 하나를 선택한다.
- [사장님 소개](http://127.0.0.1:8043/business)에서 업종과 질문을 선택하고 음성 예시를 들어본 뒤 **무료로 시작하기**를 누른다. 휴대폰 인증과 매장 대표번호 인증은 화면에 표시되는 예시 번호를 클릭해 진행한다. 연결을 미룬 경우 TALK의 **매장 연결**에서 이어간다.
- 가입 후에는 소개 화면을 건너뛴다. 로그인한 점주는 TALK의 **매장 관리**와 [점주 화면](http://127.0.0.1:8043/app)의 **고객으로 이용**으로 왕복한다. 같은 탭에서 검색 조건과 마지막 점주 메뉴를 복원한다.
- 상단 매장명에서 다른 매장을 추가로 연결하고 매장을 전환한다. 시작 화면 설정은 이 브라우저에서 시작 주소 `/`를 열 때만 적용한다. [예약 관리 바로가기](http://127.0.0.1:8043/app#bookings)는 이 설정과 무관하다.
- 예시 계정만 사용하며 실제 문자 발송과 회원가입을 차단한다. 매장 데이터는 메모리에만 남고 업종을 전환하면 예약 예시가 다시 생성된다. 고객과 점주의 예시 예약은 서로 독립적이다. 실행한 터미널에서 Ctrl+C로 종료한다.
- Playwright와 Chromium이 설치된 Python에서 `python -B -m tests.verify_mockup_preview`로 별도 포트의 모바일·PC 전환을 검사한다.

예전 문서에서 `scripts/` 바로 아래의 파일을 찾는 경우 위 용도별 폴더를 확인한다. 개발 데이터와 인증 파일은 저장소 루트를 기준으로 기존 위치를 사용한다.
