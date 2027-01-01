# CallGuard AI Lab 생성형 통화

기존 DP Call Windows 환경에서 scripts\start\start-live.cmd를 실행하고 서버 준비 문구가 표시되면 http://127.0.0.1:8016 을 연다. 기존 대사 선택형은 scripts\start\start-parking.cmd와 8015 포트를 그대로 쓴다. 종료할 때는 실행 터미널에서 Ctrl+C를 누른다.

## 준비

프로젝트의 .venv에 requirements/local.txt가 설치되어 있어야 한다. 로컬 모델이 없는 경우 기존 setup_models.py를 실행하고 PowerShell에서 아래 명령으로 Qwen3 4B를 준비한다. 모델 초기 다운로드에 네트워크와 수 GB의 공간이 필요하다.

    $env:CALLBOT_POLICY_MODEL='large'
    .\.venv\Scripts\python.exe -m shared.setup_policy

## 실험

1. 주차요금 전액 환불에서 협상 한도를 선택한다. 최초 문의 이후 추가로 허용할 대리인 발화 수다. 최대 5회 설정에서 총 13회 발화까지 가능하다. 출차 장애가 감지되면 한도보다 먼저 종료한다.
2. 추가 메모에 가상의 상황을 적는다. 예를 들어 같은 시각에 결제 알림이 두 번 왔다는 정보를 적고 확인 방법을 요구하도록 한다. 상담사는 이 메모를 직접 읽을 수 없다. 대리인이 음성으로 내용을 전달할 수 있으므로 실제 개인정보는 입력하지 않는다.
3. 통화를 시작한다. 각 발화에서 상대가 인식한 내용을 펼쳐 발음과 인식 오류를 비교한다. 재생 속도를 높이기 위해 발화 전체를 합성한 후 재생하는 동안 다음 턴을 미리 계산한다. 일시 정지해도 이미 시작한 추론은 마칠 수 있다.
4. 녹음은 WAV, 기록은 JSON으로 저장한다. 중간에 종료하면 완료된 발화만 포함한다. JSON의 role 0은 상담사, 1은 대리인이다. generation_ms는 언어 모델 처리 시간, ms는 모델 생성과 음성 합성 및 인식의 합계, gap은 브라우저에서 측정한 발화 사이의 간격이다. 테스트 스크립트의 녹음은 턴 사이에 0.25초를 삽입하므로 실제 대기 시간을 재현하지 않는다.

## 구조와 한계

parking_live.py가 Qwen3 4B 하나에 역할별로 분리된 대화 이력과 목표를 보낸다. 매번 새 문장을 생성하고 반복과 일부 잘못된 업무 처리 표현을 검사한다. Supertonic의 F1과 M1으로 합성한 음성을 16 kHz로 변환한 뒤 Zipformer가 인식한다. 상대에게는 음성 인식 결과를 전달한다. 종료 판단에는 키워드와 요청 횟수를 사용한다. 두 역할은 문맥을 틀리게 해석하거나 사실과 다른 말을 할 수 있다. 문장 검사는 의미를 완벽히 검증하지 않는다. 실제 결제, 고객 DB, 전화망과 연결되지 않는다.

## 검증

    .\.venv\Scripts\python.exe -B -m tests.test_parking_live
    .\.venv\Scripts\python.exe -B -m tests.test_live_calls

두 번째 명령은 서버가 필요하며 negotiation-a, negotiation-b, exit-help, discount-review 이름의 WAV와 JSON을 다시 쓴다. 같은 조건에서도 생성 결과와 인식 결과가 달라질 수 있다.
