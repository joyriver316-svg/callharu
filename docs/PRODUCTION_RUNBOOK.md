# 콜하루 운영 서버 관리

운영 서버는 `callharu@175.126.123.181`이며 기본 경로는 `/home/callharu/callharu-prod`이다. 운영용 SSH 키는 Windows의 `%USERPROFILE%\.ssh\callharu_prod`를 사용한다. 서버의 docker 그룹은 호스트 관리자에 준하는 권한이 있으므로 키를 공유하지 않는다.

## 첫 관리자 등록

1. Windows에서 `scripts\start\Open-Callharu-Prod-Admin.cmd`를 실행한다. 로컬 8017 포트가 이미 사용 중이면 해당 프로그램을 먼저 확인한다.
2. 터널에 오류가 없는지 확인하고 [로컬 관리자 화면](http://127.0.0.1:8017/admin)에서 첫 관리자 이름과 아이디, 12자 이상의 비밀번호를 직접 지정한다.
3. 터널 창을 닫고 [운영 관리자](https://admin.callharu.kr/admin)에 로그인한다. 외부에서 첫 관리자 등록 요청은 403으로 차단한다.

## 운영 구성

| 항목 | 설정 |
| --- | --- |
| 앱 | `callharu-prod` · 호스트 127.0.0.1:8017 |
| DB | `callharu-prod-mariadb` · MariaDB 11.4 · `callharu_prod` · 외부 포트 없음 |
| DB 볼륨 | `callharu-prod_database` |
| 웹 | [홈](https://callharu.kr/), [점주](https://callharu.kr/app), [소개](https://callharu.kr/business), [TALK](https://talk.callharu.kr/) |
| 전화 | `wss://tel.callharu.kr/phone/stream` · 인증 없는 연결은 거절 |
| Nginx | `/etc/nginx/conf.d/zz-callharu-prod.conf` · 원본은 `infra/callharu-prod.conf` |
| TLS | `/etc/callharu/fullchain.pem`, `/etc/callharu/tls.key` · 2027-07-12 23:59:59 UTC 만료 · 수동 갱신 |
| TALK | `/var/www/callharu/current` · 기존 PWA 동작에 따라 브라우저에서 기본 도메인으로 이동 |
| 지속 파일 | `secrets/`, `public-keys/`, `models/`, `data/`, `backups/` |
| 모델 | Qwen3 1.7B, llama.cpp, 다국어 임베딩, Zipformer, Supertonic, Whisper, SenseVoice |

운영 서버에 품질센터, 개발 릴레이, 개발 DB를 구성하지 않았다. 진단 화면에서 쓰는 공용 JS와 CSS, 정책 반영 코드는 유지한다. 운영 TALK는 실제 매장 목록만 표시한다.

## 재배포

프로젝트 루트에서 다음을 실행한다. 커밋되지 않은 파일도 패키지 대상에 포함될 수 있으므로 배포 전 변경 목록을 확인한다.

```powershell
python scripts/deploy/deploy_prod.py --check
.\scripts\setup\Setup-Callharu-Prod.cmd
```

첫 명령은 패키지만 점검한다. 두 번째는 새 릴리스를 전송해 `infra/install.sh prod`를 실행한다. 앱 이미지 빌드, DB 상태 확인, DB 백업, 앱 교체, 상태 및 공개 API 확인을 거쳐 앱과 정적 파일 링크를 전환한다. 앱 기동이나 API 확인 실패 시 이전 앱을 재기동한다. DB 변경은 자동으로 되돌리지 않는다. Nginx 설정, 인증서, 모델, 운영 비밀값은 재배포로 교체하지 않는다.

서버에 접속한 뒤 다음 명령으로 확인한다.

```bash
cd ~/callharu-prod
readlink current
docker ps --format '{{.Names}} {{.Status}} {{.Ports}}'
curl -fsS https://callharu.kr/api/haru-options >/dev/null
curl -fsS https://admin.callharu.kr/policy-auth/status
```

수동 롤백은 이전에 정상 동작했던 릴리스의 경로를 확인하고 해당 릴리스의 `infra/install.sh prod`를 bash로 실행한다. 이전 버전과 현재 DB 스키마가 호환되는지 먼저 확인한다.

## 백업과 복구

배포 전마다 자동 백업한다. 별도 정기 백업이나 외부 복제는 구성하지 않았다. 수동 백업은 아래와 같다.

```bash
cd ~/callharu-prod
bash current/infra/backup-prod.sh
ls -lh backups
```

DB 덤프는 세션과 고객 정보를 포함할 수 있다. 권한을 제한하고 `data/`, `public-keys/`, `secrets/`도 별도로 암호화해 보관한다. 예약 연락처를 복호화하려면 원래의 예약 키가 필요하다. 덤프는 DB만 복원한다.

복구 시에는 운영 앱 쓰기를 중지할 시점을 정하고 최신 백업을 확보한다. 아래 명령은 **네트워크가 차단된 임시 DB에서 복원 검증만** 수행한다. 운영 DB에는 덮어쓰지 않는다. 실제 복구는 검증한 덤프를 새 영구 볼륨에 복원하고 기존 볼륨을 보존한 채 유지보수 시간에 전환한다.

```bash
cd ~/callharu-prod
set -eo pipefail
backup=$(ls -t backups/*.sql.gz | head -1)
gzip -t "$backup"
name=callharu-restore-check-$$
docker run --rm -d --network none --name "$name" --tmpfs /var/lib/mysql:rw,size=640m --memory=1g \
  -e MARIADB_DATABASE=restore_check -e MARIADB_USER=callharu_prod --env-file secrets/mariadb.env mariadb:11.4
trap 'docker stop "$name" >/dev/null' EXIT
for n in $(seq 1 60); do
  docker exec "$name" healthcheck.sh --connect --innodb_initialized && break
  sleep 1
done
gzip -dc "$backup" | docker exec -i "$name" sh -c 'MYSQL_PWD="$MARIADB_PASSWORD" mariadb -u callharu_prod restore_check'
docker exec "$name" sh -c 'MYSQL_PWD="$MARIADB_PASSWORD" mariadb -N -u callharu_prod restore_check -e "SHOW TABLES"' | wc -l
docker stop "$name"
trap - EXIT
```

## 운영 전 확인할 값

- KAT 인증은 요청에 따라 제외했다. 실통화에는 운영 인증과 전화번호, 활성 매장 매핑이 필요하다. TALK 설정은 `CALLHARU_TALK_NUMBER`, `CALLHARU_TALK_SHOPS`, `CALLHARU_TALK_LANGUAGES`를 사용한다.
- 인증 문자에는 `CALLHARU_CODE_SOLAPI_KEY`, `CALLHARU_CODE_SOLAPI_SECRET`, `CALLHARU_CODE_SOLAPI_SENDER`가 필요하다. 유료 문자 발송과 테스트 코드 노출은 꺼져 있다.
- 예약 연락처 저장에는 `CALLHARU_BOOKING_RETENTION_DAYS`가 필요하다. 자동 삭제와 관련되므로 운영 보관 기간을 결정하기 전에는 미설정으로 둔다.
- 운영 정책 반영은 별도로 검증한 공개키를 `public-keys/quality-release.pub`에 설치하고 앱을 재시작해야 한다. 서명 개인키는 운영에 복사하지 않는다. [정책 반영 절차](QUALITY_RELEASES.md)를 참고한다.
- 선택 기능인 소셜 로그인, 유료 음성·통역과 외부 문자 발송은 해당 공급자의 운영 키와 별도 활성화가 필요하다. 운영 값은 서버에서만 관리한다.
