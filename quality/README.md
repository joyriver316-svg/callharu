# 품질관리

## 개발 전화 고정 멘트

[품질센터 → 고정 멘트](https://quality-dev.callharu.kr/#prompts)에서 개발 품질센터 `admin`으로 관리한다.

1. **전체 공통** 또는 **업체별**을 선택한다. 업체별이면 매장을 고른다.
2. 언어와 멘트를 선택해 현재 전화 음원을 듣는다. 다른 언어로 바꾸면 같은 한국어 기준 문구를 찾아 표시한다.
3. 한국어 문구를 수정하고 **7개 언어 음원 생성**을 누른다. 한국어를 합성하고 영어, 일본어, 중국어 간체와 번체, 베트남어, 태국어로 자동 번역한 뒤 각 음원을 생성한다. 기존 수정본이 있다면 교체할 언어를 확인한다. 새 음원이 생성된 언어만 수정본이 교체된다.
4. **언어별 검토**에서 번역 기준과 음원을 확인한다. 생성 중 다른 화면으로 이동해도 작업은 계속된다. **실패한 언어만 다시 생성**으로 중단된 작업을 재시도한다. 외국어 문구를 직접 수정해 해당 언어만 재합성할 수도 있다.
5. 언어별로 수정본을 듣고 상호, 시간, 금액, 예외 조건을 확인한다. 확인란을 체크하고 **개발 전화에 적용**을 누르면 선택한 언어의 다음 재생부터 바뀐다. 검토 후 다시 생성하면 확인도 다시 해야 한다. **기본 문구와 음원 확인**에서 해당 언어의 초기 음원으로 복원할 수 있다.

재생은 저장된 8 kHz PCM을 WAV로 포장한다. 생성 시에만 음성 합성 서비스를 호출한다. 적용 전 수정본과 적용 상태는 개발 전화 데이터의 `prompts/registered/edits`에 저장한다. 언어별 원본 음원과 매장의 조합으로 구분하므로 같은 원본을 쓰는 다른 매장에 수정이 전파되지 않는다. 매장의 기준 문구나 합성 모델이 바뀌어 원본 음원이 교체되면 새 원본을 기준으로 다시 확인한다.

수정 범위는 개발 전화의 재생 문구와 음원이다. 매장 정책과 상담 규칙, 다른 언어, 운영 서버에는 자동 적용되지 않는다. `python -B -m unittest tests.test_prompt_editor tests.test_prompt_bank`로 격리 검증한다.

## 로컬 테스트

Windows에서는 [cmd/Callharu-Quality.cmd](../cmd/Callharu-Quality.cmd)를 더블클릭한다. 개발 MariaDB SSH 터널(127.0.0.1:33309)을 열거나 재사용하고 연결을 확인한 뒤 [품질관리 센터](http://127.0.0.1:8033/)를 연다. 이미 실행 중이면 브라우저만 연다. 처음 열린 서버 창에서 Ctrl+C를 누르면 로컬 품질센터가 종료된다. 로컬 앱을 대상으로 상담을 시험할 때는 `cmd/Callharu-DEV.cmd`로 8030도 실행한다.

점주 기능을 바꾸지 않고 음성·상담 품질을 반복 측정하기 위해 로컬 평가 도구를 한 곳에서 관리한다. 저장소 루트에서 기존 실행 명령을 그대로 쓴다.

- `python -B scripts/local_mic.py`로 [품질관리](http://127.0.0.1:8033/)를 PC에서 연다. 개발 서버의 `callharu_dev`에 SSH로 연결하므로 개발 서버 품질센터와 같은 자료를 본다. 테스트 모드에서는 서버의 임시 MariaDB에 연결한다. 진입점은 `quality/server.py`다.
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

- [개발 관리자](https://admin-dev.callharu.kr/admin)의 왼쪽 메뉴 **품질관리 센터 ↗**를 누르면 로그인 없이 새 탭으로 열린다. 관리자 프로그램이 1분짜리 1회용 입장권(`quality_tickets`)을 만들고(`admin/quality_link.py`), 품질센터가 그것을 써서 지정된 테스트 매장 계정(`CALLHARU_API_TEST_LOGIN`, 기본 `admin`)으로 들어간다(`quality/auth.py`의 `redeem`). 다른 매장 계정으로 시험하려면 품질센터 주소에서 직접 로그인한다.
- `infra/Dockerfile.quality`는 같은 버전의 개발 앱 이미지를 기반으로 빌드한다. `infra/compose.quality-dev.yaml`과 `infra/callharu-quality-dev.conf`를 사용한다. 외부에는 HTTPS와 WSS만 사용하며 호스트에 8033 포트를 공개하지 않는다.
- 배포 환경 변수는 `DEV_ROOT`(개발 서버 경로), `CALLHARU_USER`(UID:GID), `QUALITY_RELEASE`(이미지 태그)다. 서버는 `CALLHARU_QUALITY_DEV=1`로 실행한다. PC 실행 시 이 값을 지정하지 않는다.
- 서버의 `quality/data`에 고정 음성과 가져온 WAV를 보관한다. `imported/callback`과 `imported/measure`는 평가 이력과 분리한다. 재배포할 때 데이터 폴더를 교체하지 않는다.
- `quality/private/providers.json`은 서비스 계정만 읽을 수 있게 두고 컨테이너에는 읽기 전용으로 연결한다. S05와 S06의 API 인증 정보는 서버에서 관리한다. 계정 비밀번호와 인증 키는 저장소, 빌드 컨텍스트, 로그에 넣지 않는다.

## MariaDB

품질센터의 데이터베이스는 MariaDB만 사용한다. 개발 서버와 PC 모두 `callharu-dev-mariadb`의 `callharu_dev`에 연결하고, 품질센터 테이블은 `quality_` 접두사를 쓴다(점주는 `portal_`, 관리자는 `admin_`). 실행 이력, 저장에 동의한 평가 녹음, 합성 결과, 고정 답변, 용어와 검토 기록을 여기에 보관한다. DB 연결이 끊기면 저장을 중단한다.

1. 배포 계정으로 `callharu_dev`에 `quality/schema.sql`을 적용한다. MariaDB 11.4와 `utf8mb4_bin` 기준이다.
2. 개발 내부망에서만 접근하는 전용 계정에 `quality_` 테이블 각각의 SELECT, INSERT, UPDATE, DELETE 권한을 부여한다. `quality/private/mariadb.json`은 host, port, database(`callharu_dev`), user, password 필드를 포함하고 서비스 계정만 읽도록 설정한다.
3. PC에서 실행하면 로컬 앱과 같은 SSH 경로와 `callharu_dev` 계정을 쓴다. PC에서 넣은 자료는 개발 서버 품질센터에도 보인다. 자동 테스트는 [MariaDB 테스트 안내](../docs/development/mariadb.md)대로 서버의 격리 DB에 스키마를 자동으로 준비하고, `tests/verify_quality_tables.py`로 코드와 테이블 이름이 맞는지 확인한다.
