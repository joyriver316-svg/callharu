# Answerly 공유 개발 DB

## 접속

- 로컬 PC에서는 Answerly-start.cmd로 실행합니다. 고객 화면은 http://127.0.0.1:8030/app 이고 통합 관리는 http://127.0.0.1:8030/admin 입니다.
- 개발 서버는 knowlearn@175.126.146.186입니다. ~/answerly-dev-db 아래에 전용 앱과 DB 설정을 보관합니다. answerly-private-app은 서버의 127.0.0.1:8030을 사용합니다. 외부 웹이나 운영 도메인에는 연결하지 않습니다.
- answerly-dev-mariadb 컨테이너의 MariaDB 11.4는 서버의 127.0.0.1:33307에 연결되어 있습니다. 전용 볼륨은 answerly-dev-mariadb-data이고 DB와 앱 계정은 answerly_dev입니다. PC의 SSH 터널 포트는 33309입니다. 서버 앱은 ANSWERLY_PRIVATE_APP=1을 사용합니다.
- PC와 서버의 서비스 주소가 같습니다. 서버 앱을 다른 PC에서 확인하려면 로컬 8030이 비어 있는 상태에서 SSH로 서버의 127.0.0.1:8030을 PC의 127.0.0.1:8030으로 포워딩하세요. 앱은 Host 및 Origin을 검사합니다.
- SSH 등록 키와 .home/answerly_known_hosts를 확인하세요. 암호와 키는 저장소에 넣지 않습니다. MariaDB 컨테이너를 새로 만들면 볼륨과 계정 확인 후 scripts/dev_maria.py와 scripts/deploy_private_app.py의 고정된 컨테이너 식별자를 함께 갱신합니다. 단순 재시작에는 변경이 필요 없습니다.

## 데이터 및 복구

- portal_ 테이블은 고객·신청·예약, admin_ 테이블은 계정·권한·정책·통화, portal_shop_data는 매장별 가게 정보와 학습 자료를 저장합니다. 매장 자료는 버전 충돌 시 저장을 거절합니다. 음성 및 검색 캐시는 각 앱에서 다시 생성합니다.
- 최초 이관 시 앱을 멈추고 scripts/migrate_development.py copy로 SQLite 두 개와 매장 JSON을 가져왔습니다. 재실행으로 기존 데이터를 덮어쓸 수 없습니다. .home/pre-maria-20261223-002555에 이관 전 원본과 검증 목록 및 예약 키가 있습니다. 기존 data/development의 SQLite와 JSON은 이후 변경을 반영하지 않습니다.
- 통합 관리의 시스템 관리에서 백업과 검증을 실행합니다. 앱을 실행한 장치의 data/development/backups 아래에 세션을 제외한 answerly_dev.sql과 SHA-256 목록이 생깁니다. DB 덤프와 함께 예약 암호화 키 .home/booking-sqlite.key를 안전하게 별도 보관하세요.
- 복구할 때는 새로 생성한 격리 DB에 먼저 복원합니다. 트리거 DEFINER가 복구 대상 계정과 맞는지 확인합니다. 양쪽 앱 쓰기를 중단하고 최신 백업을 따로 확보한 뒤 고객, 관리자, 매장 정보와 예약 키를 검증하고 전환합니다. 이관 전 파일로 되돌리면 이관 후 데이터가 누락됩니다.
- 운영용 .env, 운영 DB 및 운영 배포 명령을 개발 앱에 사용하지 않습니다. scripts/deploy_private_app.py는 사전 구성된 개발용 DB와 infra/Dockerfile.dev-db-app 이미지가 있는 서버의 최초 설치 전용입니다.

## 확인

프로젝트 가상 환경의 Python을 사용합니다.

- tests/verify_shared_dev.py는 두 연결에서 동일한 MariaDB 잠금 소유자를 확인합니다.
- tests/verify_local_routes.py는 웹 경로와 서명된 테스트 전화 연결을 확인합니다. 서버에서는 docker exec answerly-private-app python tests/verify_local_routes.py로 실행합니다.
- tests/verify_dev_maria.py는 PC의 일회용 Docker MariaDB에서 관리 화면과 권한 및 모의 통화를 확인합니다. 포트 33308이 필요합니다.
- tests/verify_dev_maria.py --restore는 최신 로컬 SQL 백업을 일회용 DB에 복원하고 이관 당시의 joy1, joy2 인증값과 프로필을 비교합니다. 이후 복원본에서만 임시 암호를 사용합니다. 실제 계정 정보가 갱신된 뒤에는 원본과의 차이가 정상일 수 있습니다.
- 로컬 앱은 SSH로 음성 모델을 연결합니다. 서버 내부 앱은 전용 컨테이너 answerly-private-voice에서 음성 인식, 합성, 답변 생성 및 의미 검색을 처리합니다. 실제 전화 착신은 변경하지 않습니다.

## 개발망 음성 모델

서버의 answerly-private-app은 .home/private-voice/api.sock으로 서명된 요청을 보냅니다. 모델 컨테이너는 네트워크와 DB 볼륨 없이 작동하며 ~/answerly/models를 읽기 전용으로 사용합니다. 서버의 모델 키는 앱과 모델 컨테이너에서만 읽을 수 있게 관리합니다. 서버 내부 체험과 마이크 요청은 이 소켓으로 처리합니다. PC에서 기존 SSH 모델을 사용하는 경로는 그대로 유지합니다.

- 최초 설치 시 개발용 앱 설치를 마친 다음 infra/Dockerfile.dev-voice로 answerly-private-voice:dev 이미지를 빌드하고 서버에서 sh ~/answerly-dev-db/start-private-voice.sh를 실행합니다. Dockerfile과 시작 스크립트는 각각 ~/answerly-dev-db/build와 ~/answerly-dev-db에 배치합니다. 기존 모델 파일과 로컬 이미지 answerly-phone:server가 필요합니다.
- 모델과 개발 앱에는 Docker 재시작 정책 unless-stopped가 적용됩니다. 수동 재시작은 docker restart answerly-private-voice로 합니다. 앱이 자동으로 재연결합니다. 서버 내부에서 curl -fsS http://127.0.0.1:8030/__models로 connected가 true이고 transport가 private인지 확인합니다.
- docker exec answerly-private-app python tests/verify_private_voice.py로 합성, 한국어 인식, 예시 질문, 매장 답변 생성과 의미 검색을 검사합니다. docker exec answerly-private-app python tests/verify_local_routes.py로 7개 주소를 확인합니다. 실제 전화나 고객 계정이 필요하지 않습니다.
