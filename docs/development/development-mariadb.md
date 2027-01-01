# 개발 MariaDB와 8030 실행 환경

로컬 앱과 개발 서버의 `callharu-dev-8030`은 `callharu-dev-mariadb`의 `callharu_dev`를 사용합니다. 고객 테이블은 `portal_`, 관리자는 `admin_` 접두사를 사용합니다. 운영 데이터는 복제하지 않습니다.

## 연결

- 로컬 DB 연결은 SSH를 통해 PC의 127.0.0.1:33309에서 개발 서버 127.0.0.1:33317로 전달됩니다. 앱은 계정, DB 이름, 컨테이너 식별자를 검증합니다. 확인에 실패하면 시작을 중단합니다.
- 인증된 SSH 연결에서 33311은 내부 관리자의 Unix 소켓을, 33313은 개발 서버의 음성·AI 엔진 소켓(`admin/dev_engine.py`, 설계 `docs/callharu-api-test/local-engine.md`)을 연결합니다. 사용자 화면은 모두 8030에 있습니다. 관리자 도구는 `callharu-dev-manager`, 앱 음성은 `callharu-private-voice`가 담당합니다.
- 개발망 앱 디렉터리는 `~/callharu-dev-db/dev8030`입니다. 기존 `callharu-private-app` 컨테이너는 운영 DB에 연결하므로 중지 상태를 유지합니다. 개발 서버에서 `docker restart callharu-dev-8030`으로 개발 앱만 재시작할 수 있습니다.
- [.home 설정 준비](../guides/windows-new-pc.md) 후 `cmd/Callharu-Start.cmd`를 실행합니다. `cmd/Callharu-DEV.cmd`는 개발망 화면을 SSH로 연결합니다. 개발용 키와 백업 파일을 Git에 넣지 마세요.

## 점검

프로젝트 가상 환경에서 실행합니다.

```powershell
.venv\Scripts\python.exe -I -B scripts/start/local/local_portal.py --check-db
.venv\Scripts\python.exe -I -B tests/verify_shared_dev.py
.venv\Scripts\python.exe -I -B tests/verify_local_routes.py
.venv\Scripts\python.exe -I -B tests/verify_dev_admin.py
```

첫 검사는 읽기 전용입니다. 두 번째는 로컬 연결에서 만든 일시적인 DB 잠금의 소유자를 개발 서버에서 확인하고 바로 해제합니다. 전화 검사는 개발용 키와 `Origin: http://127.0.0.1:8030` 및 `isTest`로 준비 응답만 받습니다. 실전화, 문자, 알림 작업은 실행하지 않습니다.
