# 콜하루 MariaDB 사용 기준

점주 앱, 관리자, 전화, 품질센터, 실험·측정 도구와 자동 테스트의 관계형 데이터는 MariaDB에 저장한다. 연결할 수 없으면 오류를 반환한다. PC에 파일 DB를 새로 만들거나 예전 파일을 열지 않는다.

| 구분 | 연결 대상 | 데이터 수명 |
| --- | --- | --- |
| 점주·관리자 개발 화면 | 개발 서버의 `callharu_dev` | 계속 보관 |
| 품질관리 개발 화면 (서버와 PC) | 개발 서버의 `callharu_dev`, `quality_` 테이블 | 계속 보관 |
| 비교실, 예약 데모 기본 실행 | 서버 MariaDB의 `case_lab`, `bookings` 논리 그룹 | 계속 보관 |
| 자동 테스트와 임시 실험 | 같은 개발 MariaDB 안의 무작위 `chqa_` 테스트 DB | 테스트 프로세스 범위 |
| 매장 예약 준비 상태 확인 | 현재 MariaDB 연결 전용 임시 테이블 | 연결 종료 시 제거 |
| 운영 | 배포 환경의 `CG_DB_*` 설정 | 기존 운영 정책 유지 |

## PC에서 확인하기

개발 서버용 SSH 키와 등록된 호스트 키를 사용한다. PC에서 DB 포트를 외부에 열 필요가 없다. 테스트 연결은 `shared/db/sandbox.py`가 루프백 SSH 터널을 열어 처리한다. 테스트 전용 계정은 `chqa_`로 시작하는 DB만 관리할 수 있다. 비밀번호를 소스나 환경 파일에 복사하지 않는다.

저장소 루트에서 PowerShell로 다음 명령을 실행한다.

```powershell
.\.venv\Scripts\python.exe -B scripts/maintenance/check_mariadb.py
.\.venv\Scripts\python.exe -B -m unittest tests.test_maria_only tests.test_quality_mariadb -v
.\.venv\Scripts\python.exe -B tests/verify_dev_maria.py --restore
```

`unittest`, `pytest` 및 `tests/` 아래의 검증 스크립트는 자동으로 테스트 DB를 사용한다. 별도 테스트 프로그램을 작성하면 해당 프로세스에만 `CALLHARU_TEST=1`을 지정한다. `verify_shared_dev.py`는 개발 DB 간 연결을 확인하고 `bench_policy_search.py`는 개발 DB의 표준정책 데모 자료를 읽는다. 두 도구 모두 실제 매장 자료를 수정하지 않는다. 로컬 개발 화면을 쓸 때는 기존 실행 명령을 사용한다. 8033 기본 화면은 [품질센터](https://quality-dev.callharu.kr/)로 연결된다. 음성 모델이 필요한 테스트는 서버용 모델과 패키지를 갖춘 Linux 환경에서 실행한다.

## 코드와 백업

- `shared/db/sqlstore.py`의 `connect`와 `reader`는 MariaDB 연결을 반환한다. 경로 인자는 기존 호출부의 업무 구분을 유지하는 논리 이름이다. `callharu-beta`는 `portal_`, `policy_center`는 `admin_` 테이블을 가리킨다.
- 격리된 테스트는 `sqlstore.temporary()`와 `contextlib.closing`을 함께 쓰거나 테스트별 임시 경로를 구분자로 전달한다. 같은 경로에 대한 여러 연결은 같은 프로세스에서 데이터를 공유한다. 프로세스 강제 종료 시 테스트 DB가 남을 수 있으므로 작업 종료 후 확인한다.
- `quality/schema.sql`은 품질관리용 테이블 정의다. 품질센터 서버 계정과 테스트 계정은 별개다.
- 개발 백업은 세션 데이터를 제외한 MariaDB 덤프와 해시 목록으로 확인한다. 개발 배포 패키지에는 DB나 인증 파일을 넣지 않는다. 예전 파일 DB의 자료를 자동으로 가져오거나 삭제하지 않는다.
- WAV, 모델, 안내 음성, 내보내기 파일은 계속 파일로 보관한다. 데이터베이스가 저장하는 평가 이력 및 녹음과 별도로 관리한다.
