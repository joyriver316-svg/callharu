# Callharu 운영 배포 요청 프롬프트

> 운영 배포를 시작하기로 결정한 시점에 아래 내용을 사용하세요. 문서 저장만으로는 배포가 실행되지 않습니다.

Callharu 프로젝트의 운영 서버를 신규 구축하고 실제 배포해줘.

## 대상 서버

- 운영 서버 IP `175.126.123.181`
- 최초 접속 계정 `root`
- root 비밀번호는 내가 알고 있으며 안전한 입력 방식으로 제공할 예정
- 신규 리눅스 계정 `callharu`
- 운영 프로젝트 경로 `/home/callharu/callharu-prod`

## 기본 원칙

- 현재 개발 서버의 구성을 참고하여 운영 환경을 구축한다.
- 개발 서버는 일절 변경하지 않는다.
- 기존 운영 서버에 다른 서비스가 있다면 영향을 주지 않는다.
- 개발과 운영은 동일한 프로젝트 소스를 사용하고 환경 설정으로 구분한다.
- 품질관리(Quality) 서비스는 운영 서버에 배포하지 않는다.

## Docker 컨테이너 구성

| 개발 서버 | 운영 서버 |
| --- | --- |
| `callharu-dev` | `callharu-prod` |
| `callharu-dev-quality` | 구성 안 함 |
| `callharu-dev-mariadb` | `callharu-prod-mariadb` |

- 운영 전용 MariaDB를 독립적으로 구축한다.
- DB 이름은 `callharu_prod`로 구성한다.
- 개발 DB와 데이터, 볼륨, 네트워크, 비밀번호를 공유하지 않는다.
- MariaDB는 외부에 포트를 공개하지 않는다.
- 운영 DB는 신규 스키마로 초기화한다.
- 개발 테스트 데이터와 계정은 복사하지 않는다.

## 운영 도메인

| 주소 | 용도 |
| --- | --- |
| `https://callharu.kr` | 홈페이지 및 점주 서비스 |
| `https://admin.callharu.kr` | 관리자 서비스 |
| `https://talk.callharu.kr` | 일반 고객 TALK 서비스 |
| `wss://tel.callharu.kr/phone/stream` | 전화 연결 WebSocket 서비스 |

DNS 등록을 완료했으며 네 도메인 모두 `175.126.123.181`을 가리킨다.

- Nginx 리버스 프록시를 구성한다.
- SSL 인증서를 확인하고 필요한 경우 발급한다.
- HTTPS 및 WSS를 정상 지원한다.
- HTTP는 HTTPS로 리다이렉트한다.
- 각 도메인의 역할에 맞게 접근을 분리한다.
- 운영 화면과 API에서 개발 도메인으로 연결되지 않도록 점검한다.
- Quality 도메인은 구성하지 않는다.

## 운영 환경 설정

```dotenv
CALLHARU_ENV=prod
CALLHARU_RELEASE_MODE=prod
CG_PUBLIC_HOST=callharu.kr,admin.callharu.kr,talk.callharu.kr
CG_HOST_HOME=callharu.kr
CG_HOST_APP=callharu.kr
CG_HOST_ADMIN=admin.callharu.kr
CG_HOST_TALK=talk.callharu.kr
CG_HOST_TEL=tel.callharu.kr
CG_KAT_STREAM_URL=wss://tel.callharu.kr/phone/stream
CG_DB_HOST=callharu-prod-mariadb
CG_DB_NAME=callharu_prod
```

다음 개발 전용 기능은 운영에서 비활성화한다.

- `CALLHARU_API_TEST`
- `CALLHARU_CODE_TEST`
- `CALLHARU_API_TEST_LOGIN`
- `CALLHARU_DEV_ENGINE`
- 개발용 전화 릴레이
- 개발용 로그인 및 인증 우회
- 품질관리 서버 및 품질관리 전용 메뉴
- 개발용 목업과 테스트 기능

품질관리 서버 없이도 운영 서비스가 정상 작동하도록 관련 의존성과 API 호출을 점검한다.
기존 운영용 정책 및 릴리스 적용 기능은 유지한다.

## 서버 보안 및 계정

- 서버 OS, CPU, 메모리, 디스크, 기존 컨테이너, 포트, 방화벽, Nginx 구성을 먼저 확인한다.
- `callharu` 계정을 생성한다.
- 이후 배포는 가능한 한 `callharu` 계정으로 수행한다.
- SSH 키 기반 접속을 구성한다.
- 접속 검증 전 기존 root 접속 설정을 변경하지 않는다.
- 운영 DB 비밀번호와 예약정보 암호화 키는 새로 생성한다.
- 운영 비밀정보는 별도 파일로 관리한다.
- 비밀번호와 API 키를 소스, Git, 대화, 로그에 노출하지 않는다.
- 외부 유료 API와 실제 문자 발송은 별도 승인 없이 활성화하지 않는다.

## 배포 자동화

현재 프로젝트의 다음 파일들을 먼저 분석한다.

- `infra/compose.dev.yaml`
- `infra/compose.yaml`
- `infra/install.sh`
- `infra/setup-nginx.sh`
- `infra/tel.prod.conf.example`
- `scripts/setup/Setup-Callharu-Server.cmd`
- `shared/config/hosts.py`
- `Dockerfile`

기존 개발 배포 기능을 유지하면서 운영 배포 기능을 추가한다.

- `infra/compose.prod.yaml` 신규 구성
- `install.sh prod` 지원
- 운영 Nginx 설정 구성
- Windows에서 운영 서버에 재배포할 수 있는 전용 실행 파일 구성
- 개발과 운영 배포 대상이 혼동되지 않도록 분리
- 재배포 시 DB, 모델, 환경변수, 암호화 키, 고객 데이터 유지
- 배포 실패 시 이전 버전으로 롤백 가능하도록 구성
- 운영 DB 백업 및 복구 절차 마련

현재 작업 디렉터리의 수정 사항을 임의로 삭제하거나 초기화하지 않는다.
배포 파일은 필요한 소스만 선별하고 로컬 비밀정보는 제외한다.

## 배포 완료 검증

- [ ] `callharu` 계정 정상 접속
- [ ] `callharu-prod` 컨테이너 정상 실행 및 Health 상태 확인
- [ ] `callharu-prod-mariadb` 정상 실행 및 DB 연결 확인
- [ ] Quality 컨테이너 미구성 확인
- [ ] 운영 도메인 4개 DNS 및 SSL 확인
- [ ] 홈페이지 및 점주 화면 정상 접속
- [ ] 관리자 화면 정상 접속
- [ ] TALK 화면 및 API 정상 동작
- [ ] 전화 WebSocket 연결 경로 확인
- [ ] 개발 전용 기능과 인증 우회 차단 확인
- [ ] 운영 서비스의 개발 서버 의존성 확인
- [ ] 컨테이너 재시작 후 데이터 유지 및 자동 시작 확인
- [ ] 기존 서버 서비스에 영향이 없는지 확인

## 작업 진행 및 결과 보고

작업 시작 전 서버 현황과 기존 소스를 분석한 뒤 구축 계획을 간단하게 보고하고 실제 배포까지 진행해줘.

완료 후에는 서버 구성, 컨테이너 목록, 도메인별 검증 결과, 운영 재배포 방법, 백업 및 복구 방법, 추가로 필요한 운영 API 키 목록을 한글로 정리해줘.

개발 서버 및 기존 서비스에 영향을 주는 변경이나 데이터 삭제가 필요한 경우에는 반드시 사전에 확인받아줘.
