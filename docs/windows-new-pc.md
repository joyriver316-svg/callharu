# Answerly 새 Windows PC 설치 및 실행

기준은 GitHub의 [codex/answerly-stage17 브랜치](https://github.com/joyriver316-svg/Answerly/tree/codex/answerly-stage17), 확인한 커밋은 `1705536`입니다. Windows 64비트와 Python 3.11.9로 확인했습니다. 명령은 PowerShell에서 실행합니다.

| 사용할 목적 | 진행 순서 | 실행되는 코드 |
|---|---|---|
| 새 PC에서 소스를 수정하고 실행 | 1 → 2 → 3 → 4 → 5 | 새 PC에 받은 소스 |
| 여러 PC에서 동시에 개발망 화면과 음성 사용 | 1 → 2 → 6 → 5 | 서버에 배포된 개발 앱 |

두 방법은 같은 개발 MariaDB `answerly_dev`를 사용합니다. 한 PC에서 저장한 매장 정보·상담 자료·예약·업무는 다른 PC에서도 보입니다. 테스트할 때는 예시 고객을 사용하세요. 한 PC에서 두 방법을 동시에 쓰면 8030 포트가 충돌합니다.

## 1. 소스 받기

Git for Windows, Windows OpenSSH 클라이언트를 준비합니다. 소스를 직접 실행할 경우 Python 3.11 64비트와 uv도 준비합니다. 아래는 설치가 안 된 도구만 선택해 실행하는 예입니다.

```powershell
winget install --id Git.Git -e
winget install --id Python.Python.3.11 -e
winget install --id astral-sh.uv -e
```

설치 후 PowerShell을 다시 열고 아래 명령을 실행합니다. `ssh.exe` 또는 `scp.exe`가 없으면 Windows 선택적 기능의 OpenSSH 클라이언트를 설치합니다. 비공개 저장소라면 접근 권한이 있는 GitHub 계정으로 로그인합니다.

```powershell
Get-Command git,ssh.exe,scp.exe,ssh-keygen.exe
New-Item -ItemType Directory -Force "$HOME\source" | Out-Null
Set-Location "$HOME\source"
git clone --branch codex/answerly-stage17 --single-branch https://github.com/joyriver316-svg/Answerly.git
Set-Location .\Answerly
git status -sb
git log -1 --oneline
```

이미 받은 폴더라면 다시 복제할 필요가 없습니다. 작업을 저장한 뒤 `git switch codex/answerly-stage17`과 `git pull --ff-only`로 갱신하세요. 이하 명령은 모두 Answerly 폴더에서 실행합니다.

## 2. 새 PC의 SSH 접속 준비

개발 서버는 `knowlearn@175.126.146.186`입니다. GitHub 권한과 서버 SSH 권한은 별개입니다. 현재 Windows 모델 실행기는 `%USERPROFILE%\.ssh\id_rsa`를 직접 지정합니다.

1. 아래 명령으로 새 PC의 키를 확인합니다. 기존 파일이 있으면 덮어쓰지 않습니다.
2. 개발 서버 관리자에게 공개키 `id_rsa.pub`만 전달해 등록합니다. 개인키는 다른 PC에서 복사하거나 Git에 넣지 않습니다.
3. 암호가 있는 키를 쓰는 경우 Windows ssh-agent를 시작하고 `ssh-add "$HOME\.ssh\id_rsa"`로 키를 로드합니다. 실행기는 비밀번호를 대화식으로 묻지 않습니다.

```powershell
New-Item -ItemType Directory -Force "$HOME\.ssh" | Out-Null
if (!(Test-Path "$HOME\.ssh\id_rsa") -and !(Test-Path "$HOME\.ssh\id_rsa.pub")) {
    ssh-keygen -t rsa -b 4096 -f "$HOME\.ssh\id_rsa"
}
ssh-keygen -lf "$HOME\.ssh\id_rsa.pub"
```

기존 PC 또는 관리자에게 **검증된 서버 공개 호스트 키 파일** `.home\answerly_known_hosts`를 받아 새 PC의 같은 경로에 둡니다. `.home` 폴더 전체를 복사하지 마세요. 아래 지문을 별도 경로로 확인한 관리자 값과 대조합니다. 불일치하면 연결을 중단하고 관리자에게 키 교체 여부를 확인합니다.

- 확인한 ED25519 지문은 `SHA256:UAiZ8GXH5AzTE2f/5nnFIDABQR7NwJywFbNQWZj66iI`입니다.
- 개발 앱과 DB는 서버의 루프백에서만 수신합니다. 새 PC에 외부 DB 포트를 열거나 Docker, MariaDB를 설치할 필요가 없습니다.

```powershell
ssh-keygen -lf .home\answerly_known_hosts
$sshOptions = @('-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','UserKnownHostsFile=.home/answerly_known_hosts','-o','ConnectTimeout=10')
$server = 'knowlearn@175.126.146.186'
ssh @sshOptions $server 'curl -fsS http://127.0.0.1:8030/__models'
```

서버에서 `"connected":true`, `"transport":"private"`가 나오면 개발망 음성 모델이 연결된 상태입니다. 위 변수는 새 PowerShell을 열면 다시 지정하세요. **서버 앱만 이용한다면 6단계로 이동**합니다.

## 3. 직접 실행할 PC에 Python과 개발용 파일 설치

### Python 환경

```powershell
py -3.11 -V
uv --version
uv venv --python 3.11 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt -r requirements-local-search.txt sherpa-onnx==2.0.4
New-Item -ItemType Directory -Force data\development,.models | Out-Null
```

기본 API, 검색·그래프, 한국어 음성 인식까지 포함합니다. `.venv`는 PC마다 새로 만드세요. uv로 만든 환경은 pip가 없어도 됩니다.

### 공용 개발 DB용 키

개발 DB를 직접 사용할 권한이 있는 개발자만 다음 두 파일을 받습니다. 서버의 개발 앱 폴더에서 SSH로 가져오는 예입니다. 기존 파일이 있으면 자동으로 덮어쓰지 않습니다.

```powershell
foreach ($key in @('remote-dev.key','booking-sqlite.key')) {
    $dest = ".home\$key"
    if (!(Test-Path $dest)) {
        scp @sshOptions "${server}:answerly-dev-db/app/.home/$key" $dest
        if ($LASTEXITCODE -ne 0) { throw "개발 키 복사 실패 $key" }
    }
    if ((Get-Item $dest -ErrorAction Stop).Length -eq 0) { throw "빈 키 파일 $key" }
}
git check-ignore .home/remote-dev.key .home/booking-sqlite.key
```

- `remote-dev.key`는 전용 개발 MariaDB 계정의 인증 파일입니다.
- `booking-sqlite.key`는 기존 예약 연락처의 암호화 키입니다. MariaDB 전환 뒤에도 같은 이름을 사용합니다. **첫 실행 전에 기존 개발 키를 받아야 합니다.** 임의 생성 시 PC마다 암호화 키가 달라질 수 있습니다.
- `local-kat.key`는 개발 전화 경로 테스트용으로 PC마다 첫 실행 시 생성됩니다. 운영 전화 키를 가져오지 않습니다.
- 개발 키는 본인만 접근 가능한 폴더에 보관하세요. 운영 `.env`, DB 덤프, 개인 SSH 키, 세션, 로그는 GitHub에 올리지 않습니다.

### 검색 및 음성 인식 모델

새 PC에서 현재 PC와 같은 검색과 실시간 음성 인식을 쓰려면 아래 세 폴더를 준비합니다. 합계 약 510MB이며 큰 언어 모델과 음성 합성 모델은 서버에 유지됩니다.

```powershell
foreach ($name in @('policy-embed','zipformer-ko','sensevoice-ko')) {
    scp @sshOptions -r "${server}:answerly/models/$name" .models/
    if ($LASTEXITCODE -ne 0) { throw "모델 복사 실패 $name" }
}
.\.venv\Scripts\python.exe -B -c "import sys;sys.path.insert(0,'scripts');import local_portal,local_stream,local_vectors;print(bool(local_stream.streaming()),bool(local_stream.alternative()),local_vectors.encoder()(['가게 안내']).shape)"
```

예상 결과는 `True True (1, 384)`입니다. `.models\policy-embed\tokenizer.json`처럼 모델 폴더가 한 번만 중첩됐는지 확인하세요. 선택 사항인 대기 안내음은 기존 개발 PC의 `data\development\wait10-F1.wav`, `wait10-F2.wav`, `wait10-M1.wav` 세 파일만 같은 위치에 복사합니다. 없어도 대화할 수 있습니다.

## 4. 새 PC에서 직접 실행

```powershell
.\Answerly-start.cmd
```

브라우저에 [고객 앱](http://127.0.0.1:8030/app)이 열립니다. 주소는 `localhost` 대신 `127.0.0.1`을 그대로 사용합니다. [서버 식별 정보](http://127.0.0.1:8030/__home)에 `MariaDB answerly_dev`가 표시되는지 확인합니다.

- DB 연결은 PC의 `127.0.0.1:33309` → SSH → 서버의 `127.0.0.1:33307`입니다. 서버의 3306을 사용하지 않습니다.
- [모델 상태](http://127.0.0.1:8030/__models)에서 `connected`가 `true`이고 `transport`가 `ssh`이면 개인 상담 모델 연결이 완료됐습니다. 처음에는 `connecting`으로 표시될 수 있습니다.
- 현재 로컬 실행기의 임시 모델 컨테이너 이름은 `answerly-dev-models-8030`으로 고정돼 있습니다. 다른 PC가 이미 사용 중이면 두 번째 PC의 모델이 연결되지 않을 수 있습니다. 동시에 이용할 때는 6단계를 권장합니다. 다른 사람의 컨테이너를 중지하지 마세요.
- 로컬 실행 시 마이크 전체 녹음 재인식과 공개 체험 일부 요청은 `answerly.dplab.co.kr`의 HTTPS 음성 API로 전달될 수 있습니다. 민감한 자료를 입력하지 마세요. 개발 전용 음성 경로만 이용하려면 6단계를 선택하세요.
- SSH 음성 모델이 20분 동안 사용되지 않아 종료되면 `.\Answerly-Models.cmd` 실행 후 화면을 새로고침합니다. 로컬 앱 종료는 `.\Answerly-stop.cmd`입니다.

## 5. 7개 주소와 음성 확인

| 용도 | 주소 | 기대 결과 |
|---|---|---|
| 기본 | [루트](http://127.0.0.1:8030/) | 307 후 /app 이동 |
| 고객 | [고객 앱](http://127.0.0.1:8030/app) | 200, 기존 개발 고객 계정으로 로그인 |
| 체험 | [포털](http://127.0.0.1:8030/portal) | 200, 예시 질문 체험 |
| 관리자 | [통합 관리](http://127.0.0.1:8030/admin) | 200, 개발 관리자 계정 사용 |
| 신청 | [사전 신청 관리](http://127.0.0.1:8030/leads) | 200, 관리자·담당자 권한 필요 |
| 전화 테스트 | `ws://127.0.0.1:8030/phone/stream` | 서명된 테스트 연결에서 ready |
| 개발 전화 테스트 | `ws://127.0.0.1:8030/phone-dev/stream` | 서명된 테스트 연결에서 ready |

직접 실행한 경우 아래 검사를 실행합니다. 첫 명령은 웹과 전화 경로를, 두 번째 명령은 로컬과 서버가 같은 개발 DB에 연결됐는지 점검합니다. 두 번째는 개발 앱 컨테이너 실행 권한이 필요합니다.

```powershell
.\.venv\Scripts\python.exe -B tests\verify_local_routes.py
.\.venv\Scripts\python.exe -B tests\verify_shared_dev.py
```

전화 두 경로는 브라우저 주소창에서 열면 HTTP 426, 서명 없는 WebSocket은 403이 정상입니다. 자동 점검의 `unsigned rejected, signed ready`가 두 번 나오면 됩니다. 실제 전화 발신이나 착신 변경은 없습니다.

기존 `joy1` 또는 `joy2`로 로그인한 뒤 [고객처럼 질문하기](http://127.0.0.1:8030/app#test)에서 저장된 가게 정보로 질문합니다. 마이크 권한을 허용하고 인식 결과와 ‘▶ 듣기’를 확인합니다. [AI 발신 연습](http://127.0.0.1:8030/app#outbound)은 예시 고객으로 시작하고 ‘전화 받기’를 누릅니다. 결과를 남기지 않으려면 ‘연습 중단’을 누르세요. 완료한 연습은 공유 개발 DB에 기록되며 대기 업무가 생길 수 있습니다.

## 6. 여러 PC에서 동시에 사용하기

서버에 이미 실행 중인 개발 앱을 SSH로 열면 PC에 DB 키나 모델을 복사할 필요가 없습니다. PC에서 작성한 코드 변경은 이 화면에 반영되지 않습니다. 2단계의 SSH 접속 준비 후 로컬 8030이 비어 있는 상태에서 실행하세요.

```powershell
ssh @sshOptions -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -N -T -L 127.0.0.1:8030:127.0.0.1:8030 $server
```

창에 출력이 없어도 정상입니다. 창을 유지하고 [고객 앱](http://127.0.0.1:8030/app)을 엽니다. 5단계의 주소는 동일합니다. [모델 상태](http://127.0.0.1:8030/__models)는 `private`로 표시됩니다. 사용을 마치면 해당 창에서 Ctrl+C를 누릅니다.

서버 방식에서는 서버의 전화 테스트 키를 사용해야 합니다. PC로 키를 내려받지 않고 별도 PowerShell에서 프로젝트 폴더로 이동해 아래 명령을 실행합니다.

```powershell
ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=.home/answerly_known_hosts knowlearn@175.126.146.186 'docker exec answerly-private-app python tests/verify_local_routes.py'
```

## 7. 문제 해결

| 증상 | 먼저 확인할 사항 |
|---|---|
| SSH 인증 거부 | 공개키 등록, `ssh-add -l`, Windows OpenSSH 사용 여부, 기본 키와 `id_rsa` 일치 여부 |
| 호스트 키 오류 | 프로젝트 루트에서 실행했는지, 검증된 `.home\answerly_known_hosts`가 있는지 확인 |
| 연결 거부 | `Get-Content .home\server.log -Tail 40`으로 시작 실패 원인 확인. 서버 접속 방식은 터널 창 확인 |
| 포트 충돌 | `Get-NetTCPConnection -LocalPort 8030,33309 -State Listen -ErrorAction SilentlyContinue`로 사용 중인 프로세스 확인 |
| DB 연결 실패 | 개발 키·SSH·서버 컨테이너 상태 확인. 컨테이너 재생성 시 고정된 식별자를 서버 관리자와 확인 |
| 글만 보이고 소리가 안 남 | `/__models`, 모델 중복 실행, ‘음성으로 듣기’, 브라우저 마이크·오디오 권한 확인 |
| 일부 검색 또는 인식이 느림 | 3단계 모델 로드 검사와 `requirements-local-search.txt` 설치 확인 |

새 PC 설치에는 운영 배포, DB 재이전, Nginx 설정, 전화 라우팅 변경이 필요하지 않습니다. `Answerly-DEV.cmd`, `Answerly-Install-Model-API.cmd`, `scripts/migrate_development.py copy`는 이 설치 절차에서 사용하지 않습니다.
