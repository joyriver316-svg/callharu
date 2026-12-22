# Answerly 매장 예약 시스템 개발계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal** 미용실·네일샵 사장님이 AI가 받은 예약 요청을 휴대폰에서 처리하고, 실제 확정·방문 기록을 근거로 고객에게 안내한다.

**Architecture** 기존 FastAPI 포털에 매장 예약 모듈을 추가한다. 웹 상담과 수신 전화는 같은 예약 명령을 사용하고, 예약 결과와 발송 대기 건을 한 트랜잭션에서 저장한다. 네이버 사용 매장은 네이버를 최종 일정표로 유지한다.

**Tech Stack** Python 3.11, FastAPI, shared/sqlstore.py, MariaDB, 테스트용 SQLite, 기존 HTML·JS·CSS, unittest.

**Spec** [SALON12 개발지시서 제5~7조](../../Answerly_SALON12_Codex_개발지시서_v1.0.md)와 아래 운영 시나리오. 기준은 2026-12-22 작업본(e6cef58 및 로컬 변경)이다. 일정과 초기 설정값은 제안이다.

## 공통 제약

- [README](../../../README.md)와 shared/sqlstore.py 기준으로 PC의 data/도 운영 MariaDB를 가리킨다. 앱을 가져오기 전에 임시 경로와 가짜 발송기를 주입한다. 실제 계정, 전화, 문자, 운영 DB를 자동 테스트에 사용하지 않는다.
- portal/lead_*.py와 /api/appointment는 도입 상담용이다. portal/booking_demo.py, 모의 업무, 로컬 연습은 실예약 권한이 없다. 기존 자료를 자동 이전하지 않는다.
- 초기에는 businesses.id 한 개를 매장 하나로 본다. 담당자는 일정 자원이며 로그인 권한이 없다. 모든 조회와 변경은 서버가 결정한 uid에 한정한다.
- portal/salon.py의 확정 금지 원칙을 유지한다. 모델은 고객 의도만 추출한다. 예약 저장 성공 후 서버가 반환한 상태별 고정 문구만 읽는다.
- 기존 작업 중인 portal/work.js, scripts/local_portal.py와 로컬 상담 변경은 보존한다. 개발용 화면에서 운영 예약 변경을 기본 차단한다.

## 검토할 실패 사례

| 상황 | 기대 결과 | 검증 작업 |
|---|---|---|
| 다른 가게의 예약 번호를 전달 | 존재 여부도 노출하지 않고 404 | 1 |
| 마감 직전 긴 시술, 휴게시간·정리시간 겹침 | 후보에서 제외 | 2 |
| 동시 확정, 변경 도중 충돌 | 1건만 확정, 변경 실패 시 원래 자리 유지 | 3 |
| 고객이 같은 말을 반복하거나 통화가 끊김 | 중복 접수·허위 확정 없음 | 6~7 |
| 확정 후 취소, 동의 철회, 문자 응답 유실 | 오래된 메시지나 중복 문자 방지 | 8~9 |

## 1. 매장 운영 시나리오

| 사장님이 선택한 방식 | 고객에게 제공하는 기능 | 최종 일정 기준 |
|---|---|---|
| 비활성(off, 기본) | 기존 상담·예약 방법 안내 | 기존 운영 유지 |
| 네이버 사용(naver_manual) | 네이버 링크 또는 희망 시간 접수. 잔여석·확정 약속 금지 | 사장님이 네이버에 등록하고 결과를 기록 |
| 자체 승인제(owner) | 빈 시간 제안 후 요청 접수 | 사장님 승인 시 재검사 |
| 자체 자동 확정(auto) | 고객이 시간·담당자·시술을 재확인하면 즉시 처리 | Answerly가 단독으로 관리하는 일정만 허용 |

**첫 시범 매장의 하루**  
고객이 “내일 3시에 지은 선생님께 커트 가능할까요?”라고 묻는다. AI가 오후 여부와 정확한 날짜, 연락처를 재확인한다. 네이버 매장에서는 “내일 오후 3시 커트 요청을 접수했습니다. 매장에서 확인한 뒤 알려드립니다”라고 안내한다. 사장님은 대기 카드에서 네이버를 열고 실제 등록 후 ‘네이버 등록 완료’를 누른다. 자리가 없으면 대체 시간을 제안하고 고객 동의 후 처리한다. 고객이 연락되지 않으면 대기로 유지한다.

**사장님 화면**  
포털 ‘예약·업무’ 아래 ‘매장 예약’을 추가한다. 첫 화면 상단에 대기 건수·가장 오래 기다린 시간·오늘 확정·방문 완료를 표시한다. 대기함은 방문일과 무관하게 오래된 요청부터, 오늘 일정은 시간순으로 표시한다. 담당자 필터, 날짜 이동, 수동 등록, 휴무·시간 차단, 변경·취소, 방문 완료·노쇼, 발송 상태를 제공한다. 네이버 매장은 ‘Answerly에서 접수한 건만 표시’와 마지막 수동 확인 시각을 상시 노출한다. 화면이 열려 있을 때 30초 간격 갱신과 즉시 새로고침을 제공하고, 화면이 닫혔을 때 신규 요청은 사장님 문자로 알린다.

**설정 순서**  
운영 방식 → 영업일·휴무 → 담당자와 근무시간 → 서비스·가격·소요시간·정리시간 → 담당자별 가능 시술 → 승인·알림 정책 → 모의 예약 → 활성화. 기존 SALON12 자료에서 후보만 채우고 사장님 검토를 거친다. 로컬 PC 전용 데이터는 자동 업로드하지 않는다. 결제·예약금, 여러 자원 동시 배정, 자정 넘는 근무, 다지점 통합은 첫 버전에서 제외한다.

## 2. 저장 구조와 API 계약

신규 portal/store_booking.py가 install(portal)과 SCHEMA를 제공한다. portal/answerly_portal.py에서 기존 studio_service와 같은 방식으로 등록한다. shared/sqlstore.py의 스키마 변환을 거친 실제 키·인덱스까지 테스트한다.

| 신규 테이블 | 핵심 필드와 제약 |
|---|---|
| store_booking_config | uid PK, mode, revision, timezone, slot_min, policy_json, naver_url. 담당자·시술은 재사용하지 않는 고정 ID로 설정에 보관 |
| store_blocks | uid, staff_id, start_at, end_at, reason. 전체 휴무 포함 |
| store_bookings | id, uid, source, mode, status, start_at, end_at, busy_until, staff_id, service_id, snapshot, contact_id, version, created_at, updated_at. (uid,staff_id,start_at), (uid,status,created_at) 인덱스 |
| store_contacts | uid, id, 암호화한 이름·전화번호, purge_at. 키는 DB 외부 관리. 목록에는 마스킹 값만 반환 |
| store_booking_events | uid, booking_id, actor, action, from_version, to_version, at, command_key, payload_digest, result. (uid,command_key) 유일. 원문·연락처 제외 |
| store_booking_changes | uid, booking_id, base_version, kind, proposed_json, status. 원예약을 유지하며 변경·취소 요청 관리 |
| store_booking_channels | project_id 유일, uid, enabled, verified_at. 수신 프로젝트와 매장 연결은 운영자가 검증 |
| store_booking_outbox | uid, booking_id, version, recipient_role, kind, due_at, state, attempts, lease_until, provider_id, dedupe_key 유일. 본문 대신 템플릿 참조 |
| store_booking_consents | uid, contact_id, purpose, source, notice_version, granted_at, revoked_at, expires_at. 목적별 이력 유지 |
| store_booking_feedback | uid, booking_id, token_digest 유일, expires_at, score, comment, used_at. 1회 응답 |

시간은 UTC epoch 초로 저장하고 Asia/Seoul 기준으로 표시한다. 시작 간격 기본 15분, 한 담당자당 동시 1명. 시술 당시의 명칭·가격·소요시간·정리시간을 보존한다. 겹침 조건은 `existing.start_at < new.busy_until AND existing.busy_until > new.start_at`이다. 대기는 자리를 차지하지 않는다. 확정 건과 차단 시간만 가용 시간을 줄인다. 담당자 미지정 요청은 확정 전에 반드시 한 명을 배정한다.

- requested → confirmed / declined / cancelled. confirmed → completed / no_show / cancelled. 변경은 같은 ID에서 version을 올린다. 종료 상태에서 추가 변경을 거부한다. 방문 완료는 사장님이 직접 기록한다.
- 변경·취소 요청은 별도 대기 건으로 남기고 실제 처리 시 기존 version을 확인한다. 네이버 건은 네이버에서 먼저 처리해야 한다. 2시간 이내 요청은 직원 확인을 강조하되 접수를 막지 않는다.
- 사장님 API 기본 경로 /api/store-booking. GET·POST /config, GET /day?date=YYYY-MM-DD, GET /pending, GET /slots, POST /blocks, POST /bookings, POST /bookings/{id}/actions. 기존 portal.current(db,request) 사용. 변경에는 commandKey와 기존 객체의 expectedVersion 필수. 401 미인증, 404 타 매장, 409 충돌, 422 잘못된 입력. 같은 키와 같은 내용은 최초 결과를 반환하고 같은 키에 다른 내용은 거절한다.
- 예시 요청 `{"action":"confirm_external","expectedVersion":1,"commandKey":"owner-42-v1","externalChecked":true}` → `{"id":42,"status":"confirmed","version":2,"authority":"naver_manual"}`. 확인 주체와 시각은 서버에서 기록한다. 외부 확인 표시는 API 검증이 아님을 UI에 명시한다.
- 공개 상담은 기존 /api/service/chat의 access·conversation 검증을 재사용한다. 별도 POST /api/service/booking은 일회용으로 발급한 상담별 요청 키와 구조화된 입력을 받는다. 실행 직전에 running, verified, revision, 예약 설정, 고객 최종 확인을 다시 검사한다. 공개 응답에 고객 목록·내부 메모를 포함하지 않는다. 변경·취소는 초기에는 본인 확인을 거친 사장님만 실행한다.

## 3. 구현 순서

각 작업에서 먼저 실패 테스트를 작성하고 아래 명령으로 실패 원인을 확인한다. 구현 후 같은 명령으로 전부 통과하면 해당 작업 파일만 검토·커밋한다. 명령의 python은 프로젝트 Python 3.11 가상환경이다. 공통 테스트 도우미는 tests/store_booking_case.py에 둔다.

### 1. 격리 환경과 매장 권한

파일 `portal/store_booking.py`, `portal/answerly_portal.py`, `tests/store_booking_case.py`

- [ ] tests/test_store_scope.py에 실패 테스트를 작성한다. 기대 결과는 다음과 같다.
  - test_cross_shop에서 A 세션으로 B 예약 조회·수정 시 404, 비로그인 401, 설정 없는 매장 off, 테스트 중 외부 DB 연결 0회
- [ ] `python -m unittest discover -s tests -p "test_store_scope.py" -v`로 구현 전 실패를 확인한다.
- [ ] install(portal) -> None과 owner(db, request) -> int를 구현한다. 임시 SQLite에서 스키마를 두 번 적용하고 별도 MariaDB 테스트 인스턴스에서도 유일키를 확인한다. 운영 연결 기본값으로 대체하지 않는다.
- [ ] 같은 명령으로 전체 통과를 확인하고 ‘격리 환경과 매장 권한’ 단위로 커밋한다.

### 2. 매장 설정과 예약 가능 시간

파일 `portal/store_schedule.py`, `portal/store_booking.py`

- [ ] tests/test_store_slots.py에 실패 테스트를 작성한다. 기대 결과는 다음과 같다.
  - test_close_boundary에서 18시 마감, 시술 60분과 정리 15분이면 16:45 허용, 17:00 제외. 휴무·점심·미지원 시술·과거 시간 제외, 네이버 모드는 빈 시간 비공개
- [ ] `python -m unittest discover -s tests -p "test_store_slots.py" -v`로 구현 전 실패를 확인한다.
- [ ] available(db, uid, day, service_id, staff_id, now) -> list[dict]로 영업시간과 근무시간 교집합에서 차단·확정을 뺀다. 설정 변경 시 기존 확정과 충돌하면 해당 건을 보여주고 저장을 막는다. 미처리 예약이 있으면 운영 방식 전환을 차단한다.
- [ ] 같은 명령으로 전체 통과를 확인하고 ‘매장 설정과 예약 가능 시간’ 단위로 커밋한다.

### 3. 예약 생성·확정·변경·취소

파일 `portal/store_commands.py`, `portal/store_booking.py`

- [ ] tests/test_store_commands.py에 실패 테스트를 작성한다. 기대 결과는 다음과 같다.
  - test_race에서 두 연결이 같은 담당자 겹치는 시간에 확정하면 성공 1회와 409 1회. test_move_conflict에서 기존 시간 유지. 중복 명령은 이벤트 1건, 다른 담당자는 동시 가능
- [ ] `python -m unittest discover -s tests -p "test_store_commands.py" -v`로 구현 전 실패를 확인한다.
- [ ] apply(db, uid, actor, command, now) -> dict에서 설정·권한·버전·중복 키·가용 시간을 쓰기 잠금 안에서 재검사한다. 기존 portal.database(True)의 BEGIN IMMEDIATE를 사용한다. MariaDB에서는 공용 쓰기 잠금이므로 외부 호출·모델 추론은 밖에서 실행한다. 잠금 실패 시 성공으로 응답하지 않는다.
- [ ] 같은 명령으로 전체 통과를 확인하고 ‘예약 생성·확정·변경·취소’ 단위로 커밋한다.

### 4. 네이버 수동 확인과 매장 업무 API

파일 `portal/store_booking.py`, `portal/store_commands.py`

- [ ] tests/test_store_manual.py에 실패 테스트를 작성한다. 기대 결과는 다음과 같다.
  - test_external_only에서 일반 confirm 거부, externalChecked 누락 거부, 사장님 confirm_external만 성공. 타 매장 링크·잘못된 링크 거부. 변경 요청 중 기존 일정 보존
- [ ] `python -m unittest discover -s tests -p "test_store_manual.py" -v`로 구현 전 실패를 확인한다.
- [ ] day_view(db, uid, day) -> dict와 pending(db, uid) -> list[dict]를 구현한다. 네이버 매장에서는 외부에서 확인한 건만 기록하고 기존 기록과 충돌하면 대조가 필요한 건으로 표시한다. 네이버 관리자 등록이 불가능한 상품은 고객용 예약 링크 또는 직원 연결로 안내한다.
- [ ] 같은 명령으로 전체 통과를 확인하고 ‘네이버 수동 확인과 매장 업무 API’ 단위로 커밋한다.

### 5. 사장님 모바일 화면

파일 `portal/store_booking.js`, `portal/store_booking.css`, `portal/index.html`, `portal/work.js`, `portal/answerly_portal.py`, `scripts/local_portal.py`

- [ ] tests/test_store_ui.py에 실패 테스트를 작성한다. 기대 결과는 다음과 같다.
  - test_owner_flow에서 360px·390px·데스크톱의 가로 넘침 0, 대기→등록→완료 후 재접속 상태 유지, 두 탭 중 오래된 탭은 새로고침 안내, 기존 문의함 접근 가능
- [ ] `python -m unittest discover -s tests -p "test_store_ui.py" -v`로 구현 전 실패를 확인한다.
- [ ] mountStoreBooking(root)에서 설정·대기·일정·상세 화면을 연결한다. 정적 파일 허용 목록과 로컬 화면의 스크립트 삽입 순서를 확인한다. 사장님 세션 종료 시 폴링 중지와 개인정보 초기화. tests/verify_store_home.py 패턴으로 격리 브라우저 검증을 작성한다.
- [ ] 같은 명령으로 전체 통과를 확인하고 ‘사장님 모바일 화면’ 단위로 커밋한다.

### 6. 공개 상담과 AI 예약 접수

파일 `portal/store_intake.py`, `portal/studio_service.py`, `portal/service.js`

- [ ] tests/test_store_intake.py에 실패 테스트를 작성한다. 기대 결과는 다음과 같다.
  - test_intake에서 ‘예약 방법’은 생성 0건, ‘내일 세 시’는 오전·오후 재질문, 최종 확인 전 0건, 반복 승인 1건, 비활성화 직후 409. 네이버 답변에 확정 표현 없음
- [ ] `python -m unittest discover -s tests -p "test_store_intake.py" -v`로 구현 전 실패를 확인한다.
- [ ] prepare(uid, conversation, fields, now) -> dict로 누락 항목·날짜·시각·담당자·연락처를 확인한다. 짧은 만료시간의 요청 키에 매장·상담·정규화한 입력을 결합한다. 확정 응답은 apply 커밋 뒤 생성한다. 기존 음성 생성 전에 예약 의도를 분기하고 문의함·통화 집계 중복과 학습 로그의 연락처 유입을 막는다.
- [ ] 같은 명령으로 전체 통과를 확인하고 ‘공개 상담과 AI 예약 접수’ 단위로 커밋한다.

### 7. 실제 수신 전화 연결

파일 `admin/inbound_phone.py`, `admin/store_booking_bridge.py`, `portal/store_intake.py`

- [ ] tests/test_store_phone.py에 실패 테스트를 작성한다. 기대 결과는 다음과 같다.
  - test_disconnect에서 최종 동의 전 종료 0건, 커밋 후 응답 유실 재시도 1건, 미연결 프로젝트는 기존 응대 유지, 테스트 내선은 실발송 0건
- [ ] `python -m unittest discover -s tests -p "test_store_phone.py" -v`로 구현 전 실패를 확인한다.
- [ ] 기존 respond와 Call 경로에서 handle_turn(project_id, call_id, turn_id, fields) -> dict를 호출한다. 서버가 검증한 프로젝트 매핑으로 uid를 결정하고 내부 인증을 거쳐 같은 접수 명령으로 전달한다. 회선 번호만으로 본인 확인하지 않는다. 모호한 인식·시간 초과는 직원 연결로 돌린다. docs/INBOUND.md의 테스트 내선 절차로 운영 전 검증한다.
- [ ] 같은 명령으로 전체 통과를 확인하고 ‘실제 수신 전화 연결’ 단위로 커밋한다.

### 8. 문자 발송과 예약 리마인드

파일 `portal/store_notifications.py`, `portal/store_commands.py`, `scripts/store_message_worker.py`, `infra/compose.yaml`

- [ ] tests/test_store_messages.py에 실패 테스트를 작성한다. 기대 결과는 다음과 같다.
  - test_stale_job에서 변경 전 알림·취소 후 알림 0회, 동일 작업을 두 워커가 처리해도 발송 1회, 공급자 응답 유실은 unknown 후 자동 재발송 0회
- [ ] `python -m unittest discover -s tests -p "test_store_messages.py" -v`로 구현 전 실패를 확인한다.
- [ ] enqueue(db, event) -> None과 dispatch_due(now, sender) -> int를 분리한다. 사장님 신규 요청, 고객 확정·변경·취소, 방문 24시간 전 안내를 예약한다. 지난 발송 시각은 건너뛴다. 네이버 고객 문자 기본 꺼짐. 짧은 트랜잭션으로 작업을 선점하고 직전 상태 재조회 후 잠금 밖에서 전송한다. 명확한 일시 실패만 1·5·30분 후 재시도하고 불명확한 건은 공급자 결과 대조 후 수동 처리한다. dry-run 기본값과 업체별 중지 기능을 둔다.
- [ ] 같은 명령으로 전체 통과를 확인하고 ‘문자 발송과 예약 리마인드’ 단위로 커밋한다.

### 9. 방문 후 설문과 보관 기한

파일 `portal/store_feedback.py`, `portal/store_notifications.py`, `portal/store_booking.js`, `scripts/store_message_worker.py`

- [ ] tests/test_store_feedback.py에 실패 테스트를 작성한다. 기대 결과는 다음과 같다.
  - test_consent에서 네이버에서만 얻은 번호, 동의 철회, 취소, 노쇼, 미완료는 발송 0회. test_once에서 중복·만료 응답 거절, 2점 이하 내부 알림 1회, 기한 만료 연락처 삭제
- [ ] `python -m unittest discover -s tests -p "test_store_feedback.py" -v`로 구현 전 실패를 확인한다.
- [ ] schedule_feedback(db, booking_id, uid, now) -> None으로 직접 수집한 연락처와 유효한 별도 설문 동의가 모두 있는 방문 완료 건만 2시간 뒤 발송한다. 발송 직전 재검사한다. POST /api/store-feedback은 72시간 유효한 일회용 토큰, 1~5점과 선택 의견만 받는다. 토큰 원문을 로그에 남기지 않는다. 기한별 삭제 작업과 철회 화면을 포함하고 마케팅은 분리한다.
- [ ] 같은 명령으로 전체 통과를 확인하고 ‘방문 후 설문과 보관 기한’ 단위로 커밋한다.

### 10. 시범 운영과 장애 복구

파일 `tests/verify_store_booking.py`, `docs/store-booking-runbook.md`, `portal/store_booking.py`

- [ ] tests/test_store_pilot.py에 실패 테스트를 작성한다. 기대 결과는 다음과 같다.
  - test_stop에서 접수 중단 후 기존 일정은 조회 가능, 발송 중단 후 대기 작업 전송 0건, 재개 시 만료 작업 폐기. 기존 상담·체험 예약·포털 메뉴 회귀 0건
- [ ] `python -m unittest discover -s tests -p "test_store_pilot.py" -v`로 구현 전 실패를 확인한다.
- [ ] 매장별 접수 및 발송 스위치를 분리한다. 배포 전 백업 복원 연습과 격리 MariaDB 동시성 검증을 마친다. 실패 시 발송 중지→신규 접수 차단→기존 확정 및 미처리 대조→이전 앱 복원 순서로 조치한다. 예약 데이터는 삭제하지 않는다.
- [ ] 같은 명령으로 전체 통과를 확인하고 ‘시범 운영과 장애 복구’ 단위로 커밋한다.

## 4. 일정과 출시 판단

기존 코드에 익숙한 개발자 1명, 주 5일 기준 추정이다. 외부 심사, 회선 개통, 실제 매장 교육과 시범 운영 기간은 별도다.

| 기간 | 작업 | 시연·검수 기준 |
|---|---|---|
| 1주 | 1~2 | 두 테스트 매장의 설정과 빈 시간이 분리된다 |
| 2주 | 3~4 | 수동 접수부터 확정·변경·취소까지 API로 재현한다 |
| 3주 | 5 | 사장님이 휴대폰에서 하루 예약을 직접 운영한다 |
| 4주 | 6 | 웹 음성·채팅에서 같은 요청을 한 번만 저장한다 |
| 5~6주 | 7~8 | 테스트 내선과 가짜 문자에서 전 과정을 재현한 뒤 승인된 시험 번호로 전달 결과를 확인한다 |
| 7~8주 | 9~10 | 동의 철회·장애 복구·회귀 테스트를 마치고 시범 매장에 한해 활성화한다 |

**가장 먼저 출시할 범위**  
작업 1~6을 마치면 격리 환경에서 사장님과 웹 접수 흐름을 검증한다. 7~8 및 10의 중지·복구 검증을 마치면 네이버 수동 승인 매장 한 곳에서 시범 운영한다. 설문은 작업 9가 끝날 때까지 꺼 둔다. 자체 자동 확정은 다른 일정표가 없는 별도 매장에서 검증한다.

**시범 운영 2주**  
1주차에는 사장님이 모든 요청을 확인하고 매일 네이버 원장과 대조한다. 2주차에는 확인 누락과 중복 알림을 점검한다. 실제 이중 확정·허위 확정·타 매장 노출·무동의 설문은 각 0건을 요구하고 한 건이라도 발생하면 해당 기능을 즉시 중지한다. 신규 요청 수, 최초 처리까지 중앙값·90백분위, 확정률(확정 이력이 있는 요청/전체 유효 요청), 노쇼율(노쇼/방문 완료 및 노쇼 합계), 문자 도달률을 채널별로 집계한다. 네이버 수동 입력분을 매장 전체 실적으로 표시하지 않는다.

## 5. 첫 주부터 병행할 외부 연동

1. 시범 매장의 실제 예약 유형, 관리자 등록 가능 여부, 기존 고객관리 프로그램, 네이버 기본 알림, 결제 필수 여부를 확인한다. 등록이 불가능하면 링크 안내만 제공한다.
2. [네이버 개발자센터](https://help.naver.com/service/30015/contents/17309)에 제휴 경로를 확인한다. 잔여시간 조회, 생성·변경·취소, 웹훅·재조회, 외부 ID와 중복 방지, 매장별 권한 철회, 개인정보 사용 범위, 테스트 환경을 문의한다. 승인 여부를 개발 일정의 전제로 삼지 않는다.
3. 승인되면 별도 단계에서 읽기 대조 → 누락·역순 이벤트 복구 → 시험 매장 쓰기 순으로 검증한다. 조회만 가능하면 자동 확정은 계속 차단한다. 외부 저장 결과가 불명확하면 재조회하고 확정 문자를 보류한다. 화면 자동 수집이나 사장님 계정 공유는 사용하지 않는다.
4. [관리자 등록 조건](https://help.naver.com/service/30026/contents/20632?lang=ko&osType=COMMONOS)과 [예약자 정보 사용 범위](https://help.naver.com/service/30026/contents/20636)를 출시 직전에 재확인한다. 네이버 명단을 CRM이나 설문에 가져오지 않는다. Answerly 직접 접수도 목적별 고지, 보관 기간, 발송 위탁, 철회 경로를 확정하기 전 실발송을 차단한다.
5. 문자 공급자 후보는 [SENS](https://api.ncloud-docs.com/docs/sens-sms-send)다. 발신번호 등록, 실패 결과 조회, 비용 한도, 시험 번호 허용 목록을 확인한다. 실제 발송 직후 취소처럼 회수할 수 없는 경우를 이력에 표시한다.

## 6. 후속 개발 우선순위

- 접수 누락이 많으면 사장님 아침 요약과 장기 대기 알림부터 추가한다. 이후 인증된 사장님용 AI 일정 조회를 제공한다.
- 변경 문의가 많으면 일회용 본인 확인 링크를 도입한다. 네이버 매장은 네이버 변경 화면으로 안내한다.
- 취소 공석이 많으면 대기 고객 한 명씩 제한 시간 안에 응답하도록 하고 확정 시 다시 검사한다.
- 직접 수집한 고객 데이터의 사용 범위가 정리되면 재방문 관리와 CRM을 확장한다. 예약 가격 합계는 예상액으로만 표시하고 실제 매출은 결제 자료 대조 후 계산한다.
- 다음 업종은 자원 모델을 검토한 뒤 붙인다. 음식점은 좌석·인원, 숙박은 날짜 범위가 필요하므로 직원 1명 단위의 첫 버전을 그대로 적용하지 않는다.
