# 품질관리

점주 기능을 바꾸지 않고 음성·상담 품질을 반복 측정하기 위해 로컬 평가 도구를 한 곳에서 관리한다. 저장소 루트에서 기존 실행 명령을 그대로 쓴다.

- `python -B scripts/local_mic.py`로 [품질관리](http://127.0.0.1:8033/)를 열면 기본적으로 개발 서버로 이동한다. 별도 테스트 MariaDB를 지정한 경우에는 PC에서 실행한다. 진입점은 `quality/server.py`다.
- `python -B scripts/local_voice_diagnosis.py`로 [진단 화면](http://127.0.0.1:8032/)을 연다. 진입점은 `quality/diagnosis.py`다.
- 로그인과 일부 상담 시험에는 기존 8030 연결이 필요하다. 오프라인 음성 시험은 해당 모델과 샘플을 준비한 환경에서 실행한다.

| 단계 | 위치 | 담당 |
|---|---|---|
| S01 | `s01/` | 마이크 실험, 점포·고정 문장, 용어 및 실시간 대화 |
| S02 | `s02/stt.py` | 음성 인식 결과와 기준 문장 비교 |
| S03 | `s03/answers.py` | 답변 평가 |
| S04 | `s04/speed.py` | 응답 속도 측정 |
| S05 | `s05/tts.py` | 음성 합성 비교 |
| S06 | `s06/intents.py`, `s06/intent_batch.py` | 의도 평가와 일괄 실행 |

평가 이력과 인증은 `store.py`, `auth.py`에 둔다. 공통 화면은 `web/`, 진단 전용 화면은 `web/diagnosis/`에서 관리한다. 새 평가를 추가할 때는 해당 단계의 평가 코드와 테스트를 함께 작성하고 `server.py`에 경로와 허용할 정적 파일을 등록한다.

상담에서 쓰는 음성 처리기는 `voice/`, 실제 통화 연결은 `phone/`, 운영 통화 모니터링은 `admin/monitoring/`에서 관리한다. 녹음, 평가 DB, 모델 파일은 이 소스 폴더에 넣지 않는다.

## 개발 서버

[품질 관리 센터](https://quality-dev.callharu.kr/)는 개발 서버 테스트 권한을 확인한 뒤 사용한다. PC에서 로그인한 세션은 이어지지 않는다. 상단 **PC 녹음**에서 가져온 콜백 녹음과 측정용 음성을 재생한다. 이 파일들은 S01~S06의 실행 기록에 자동으로 연결되지 않는다.

- `infra/Dockerfile.quality`는 같은 버전의 개발 앱 이미지를 기반으로 빌드한다. `infra/compose.quality-dev.yaml`과 `infra/callharu-quality-dev.conf`를 사용한다. 외부에는 HTTPS와 WSS만 사용하며 호스트에 8033 포트를 공개하지 않는다.
- 배포 환경 변수는 `DEV_ROOT`(개발 서버 경로), `CALLHARU_USER`(UID:GID), `QUALITY_RELEASE`(이미지 태그)다. 서버는 `CALLHARU_QUALITY_DEV=1`로 실행한다. PC 실행 시 이 값을 지정하지 않는다.
- 서버의 `quality/data`에 고정 음성과 가져온 WAV를 보관한다. `imported/callback`과 `imported/measure`는 평가 이력과 분리한다. 재배포할 때 데이터 폴더를 교체하지 않는다.
- `quality/private/providers.json`은 서비스 계정만 읽을 수 있게 두고 컨테이너에는 읽기 전용으로 연결한다. S05와 S06의 API 인증 정보는 서버에서 관리한다. 계정 비밀번호와 인증 키는 저장소, 빌드 컨텍스트, 로그에 넣지 않는다.

## MariaDB

품질센터의 데이터베이스는 MariaDB만 사용한다. 개발 서버에서는 `callharu-dev-mariadb`의 `callharu_quality_dev`에 연결한다. 실행 이력, 저장에 동의한 평가 녹음, 합성 결과, 고정 답변, 용어와 검토 기록을 여기에 보관한다. DB 연결이 끊기면 저장을 중단한다.

1. 배포 계정으로 전용 DB를 생성하고 `quality/schema.sql`을 적용한다. MariaDB 11.4와 `utf8mb4_bin` 기준이다.
2. 개발 내부망에서만 접근하는 전용 계정에 해당 DB의 SELECT, INSERT, UPDATE, DELETE 권한을 부여한다. `quality/private/mariadb.json`은 host, port, database, user, password 필드를 포함하고 서비스 계정만 읽도록 설정한다.
3. PC에서 독립적으로 시험하려면 `QUALITY_TEST_DB_CONFIG`에 같은 형식의 별도 연결 파일 경로를 지정한다. 테스트 DB 이름은 `callharu_quality_test_`로 시작해야 한다. 공유 개발 데이터는 개발 서버의 품질센터에서 확인한다.
