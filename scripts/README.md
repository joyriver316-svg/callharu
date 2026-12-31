# Callharu 실행 및 관리 도구

저장소 루트에서 실행한다. Windows 기본 시작과 종료는 기존 `Callharu-start.cmd`와 `Callharu-stop.cmd`를 사용한다.

| 폴더 | 용도 | 대표 파일 |
|---|---|---|
| `start/` | 관리자 접속, 데모 및 시작 명령 | `Open-Callharu-Admin.cmd`, `start_dev_admin.ps1` |
| `start/local/` | 로컬 포털, DB 연결, 모델 연결과 상담 모듈 | `local_portal.py`, `dev_tunnel.py`, `model_link.py` |
| `deploy/` | 배포 패키지 생성과 개발 서버 배포 | `package_private_dev.py`, `deploy_private_app.py` |
| `setup/` | 서버, HTTPS 및 초기 개발 환경 설치 | `Setup-Callharu-Server.cmd`, `install_private_dev.sh` |
| `maintenance/` | 데이터 이전 | `migrate_development.py`, `migrate_sqlite.py` |
| `diagnostics/` | 상태 점검, API 검사와 성능 측정 | `check_dev_login.py`, `api_test.py`, `bench_siliconflow.py` |

`local_mic.py`와 `local_voice_diagnosis.py`는 기존 [품질관리](../quality/README.md) 시작 명령을 유지한다. 실제 평가 코드는 `quality/`에 있다.
점주 목업은 `python -B labs/mockup/server.py 8042`로 실행한 뒤 [로컬 점주 화면](http://127.0.0.1:8042/app)을 연다.
일반 고객용 [TALK](../talk/index.html)는 브라우저에서 바로 열 수 있다.

예전 문서에서 `scripts/` 바로 아래의 파일을 찾는 경우 위 용도별 폴더를 확인한다. 개발 데이터와 인증 파일은 저장소 루트를 기준으로 기존 위치를 사용한다.
