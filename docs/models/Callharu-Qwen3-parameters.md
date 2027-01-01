# Callharu용 SiliconFlow Qwen3 설정 및 API 테스트

**바로 테스트하려면 5.1의 PowerShell 코드 전체를 복사하고 SiliconFlow API 키를 입력하세요.** Callharu 설치나 자체 서버 연결 없이 실행할 수 있습니다.

## SiliconFlow 화면에서 파라미터 변경하기

1. [SiliconFlow 모델 목록](https://cloud.siliconflow.com/models)에서 `Qwen/Qwen3-8B`를 검색하고 **Online Experience**를 열거나, **Playground → Chat**에서 같은 모델을 선택합니다.
2. 왼쪽 **Chat** 설정에서 **Enable Thinking → Disabled**를 선택합니다. **Max Tokens**를 **128**, **Temperature**를 **0.4**, **Top-P**를 **0.8**로 바꿉니다. 나머지 항목은 1절의 권장값과 맞춥니다.
3. 시스템 프롬프트에 “주차장 전화 상담원입니다. 매일 24시간 입출차 가능합니다. 이 정책만 근거로 한국어 한두 문장으로 답하세요.”를 입력합니다.
4. 채팅창에 “일요일 새벽 2시에도 출차할 수 있나요?”를 입력하고 실행합니다. 24시간 출차가 가능하다고 답하는지 확인합니다.

**API로 호출할 때는 요청 본문에 설정값을 직접 넣습니다.** Playground에서 값을 바꾼 뒤 5.1의 `$body`도 같은 값으로 바꾸세요. 아래 예제에는 이미 권장값을 넣었습니다. API만 테스트할 때는 화면 설정을 생략해도 됩니다.

참고 문서 · [SiliconFlow 시작 안내](https://docs.siliconflow.com/en/userguide/quickstart) · [Chat Completions 파라미터](https://docs.siliconflow.com/en/api-reference/chat-completions/chat-completions)

## 1. Callharu 권장 파라미터

현재 설정은 제공된 화면을 기준으로 합니다. 화면에 모델명이 없어 SiliconFlow 테스트 모델은 Thinking 전환을 지원하는 `Qwen/Qwen3-8B`로 정했습니다. Callharu 로컬 모델인 Qwen3 1.7B·4B와 응답 품질 및 속도가 다를 수 있습니다.

| 파라미터 | 현재 설정 | 권장 설정 | 판단 |
| --- | --- | --- | --- |
| Max Tokens | 8192 | **128** | 🔴 변경 |
| Temperature | 0.6 | **0.4** | 🟡 변경 |
| Top-P | 0.95 | **0.8** | 🟡 변경 |
| Top-K | 20 | **20** | 🟢 유지 |
| MinP | 0.00 | **0.00** | 🟢 유지 |
| Frequency Penalty | 0.0 | **0.0** | 🟢 유지 |
| Enable Thinking | Disabled | **Disabled** | 🟢 유지 |
| Thinking Budget | 4096 | 변경 불필요 | 비활성 상태 |

### 변경을 권장하는 이유

- **Max Tokens 128** — 전화 상담에서는 보통 1~3문장이 적절합니다. 불필요한 장문 생성을 제한합니다. 8192라는 상한 자체가 항상 응답을 느리게 만드는 것은 아닙니다.
- **Temperature 0.4** — 답변의 일관성을 높이고 임의적인 표현을 줄입니다.
- **Top-P 0.8** — 가능성이 낮은 단어의 선택 범위를 줄입니다.
- **Thinking Disabled** — 실시간 전화 상담에서 추가 추론으로 인한 지연을 방지합니다.

참고로 현재 화면의 `0.6 / 0.95 / 20`은 Qwen3의 Thinking 활성화 모드 공식 권장 조합입니다. 비활성화 모드의 공식 권장 조합은 `0.7 / 0.8 / 20`입니다. Callharu에는 업무 특성을 고려해 Temperature를 더 낮게 권장합니다. [Qwen3 공식 모델 문서](https://huggingface.co/Qwen/Qwen3-1.7B)

## 2. Callharu는 용도별로 설정하는 것이 가장 좋습니다

| 사용 목적 | Temperature | Max Tokens | Top-P |
| --- | --- | --- | --- |
| 고객 의도 분류 | 0.0 | 1~3 | 0.8 |
| 정책 판단 및 선택 | 0.0 | 64~160 | 0.8 |
| **실시간 고객 상담** | **0.4** | **128** | **0.8** |
| 자연스러운 인사 및 공감 | 0.55 | 100 | 0.9 |
| 가상 고객 시뮬레이션 | 0.8 | 128 | 0.9 |

모두 Thinking은 비활성화하는 것을 권장합니다.

## 3. 실제 Callharu 코드 확인 결과

이미 상당 부분 용도별로 최적화되어 있습니다.

| 소스코드 | Temperature | Max Tokens |
| --- | --- | --- |
| [live_reason.py (16행)](../../core/consultation/live_reason.py#L16) | 0 | 1 |
| [customer_calls.py (102행)](../../admin/monitoring/customer_calls.py#L102) | 0 | 120 |
| [project_calls.py (473행)](../../core/consultation/project_calls.py#L473) | 0.48 | 100 |
| [parking_live.py (356행)](../../admin/monitoring/parking_live.py#L356) | 0.55~0.78 | 112 |
| [voice_trials.py (67행)](../../admin/models/voice_trials.py#L67) | 0.55 | 100 |

**중요한 점은 화면에서 설정한 값이 Callharu API 호출에 그대로 적용된다고 보장할 수 없다는 것입니다.** 현재 코드에서 요청별로 파라미터를 직접 지정하고 있으며, 로컬 모델 워커는 일부 파라미터만 전달합니다.

## 4. 최종 추천

화면에서 하나의 기본값만 설정한다면 아래와 같이 추천합니다.

```yaml
Max Tokens: 128
Temperature: 0.4
Top-P: 0.8
Top-K: 20
MinP: 0.00
Frequency Penalty: 0.0
Enable Thinking: Disabled
Thinking Budget: 4096
```

다만 첨부 화면에는 정확한 모델명이 보이지 않아 프로젝트의 Qwen3 1.7B·4B를 기준으로 검토했습니다. 실제 통화 품질과 응답 속도를 측정한 결과는 아니며, 소스코드와 설정은 변경하지 않았습니다.

## 5. curl로 모델 API 테스트하기

SiliconFlow만 테스트할 때는 5.1까지 실행하면 됩니다. 5.2와 5.3은 Callharu 내부 개발 환경용입니다.

### 5.1 SiliconFlow 모델에 직접 요청하기

1. [SiliconFlow 글로벌 API Keys](https://cloud.siliconflow.com/account/ak)에서 **Create API Key**를 눌러 키를 복사합니다. 키는 문서에 적거나 다른 사람에게 보내지 마세요.
2. Windows PowerShell을 열고 아래 코드 전체를 붙여넣습니다. 입력창이 뜨면 복사한 키만 붙여넣고 Enter를 누릅니다. 입력한 키는 화면에 표시되지 않습니다.
3. 글로벌 API 주소는 `https://api.siliconflow.com/v1`, 요청은 `POST https://api.siliconflow.com/v1/chat/completions`입니다. 모델 ID는 `Qwen/Qwen3-8B`입니다. 이 예제는 가상 상담 질문을 한 번 전송하며 계정 요금제에 따라 비용이 발생할 수 있습니다.

```powershell
& {
$url = 'https://api.siliconflow.com/v1/chat/completions'
$model = 'Qwen/Qwen3-8B'
$secret = Read-Host 'SiliconFlow API Key' -AsSecureString
$key = [Net.NetworkCredential]::new('', $secret).Password.Trim()
if (!$key) { throw 'API 키를 입력하세요.' }
$messages = @(
    @{ role='system'; content='주차장 전화 상담원입니다. 매일 24시간 입출차 가능합니다. 이 정책만 근거로 한국어 한두 문장으로 답하세요.' }
    @{ role='user'; content='일요일 새벽 2시에도 출차할 수 있나요?' }
)
$body = @{
    model = $model
    messages = $messages
    max_tokens = 128
    temperature = 0.4
    top_p = 0.8
    top_k = 20
    min_p = 0.0
    frequency_penalty = 0.0
    enable_thinking = $false
    stream = $false
}
$file = New-TemporaryFile
try {
    [IO.File]::WriteAllText($file.FullName, ($body | ConvertTo-Json -Depth 8 -Compress), [Text.UTF8Encoding]::new($false))
    "Authorization: Bearer $key" | curl.exe -sS --max-time 125 -X POST "$url" `
        -H "@-" `
        -H "Content-Type: application/json" `
        --data-binary "@$($file.FullName)" `
        -w "`nHTTP %{http_code} | total %{time_total}s`n"
} finally { Remove-Item -LiteralPath $file.FullName }
}
```

HTTP 200이면 `choices[0].message.content`를 확인합니다. 예상 답변은 “네, 매일 24시간 입출차가 가능해서 일요일 새벽 2시에도 출차하실 수 있습니다.”입니다. `total`은 전체 응답 시간입니다.

**파라미터 비교 방법** — 위 코드의 `$body`에서 한 번에 한 항목만 변경하고 전체 코드를 다시 실행합니다. 예를 들어 `temperature = 0.4`와 `temperature = 0.6`의 답변을 같은 질문으로 비교합니다. SiliconFlow에서는 `enable_thinking`을 JSON 최상위에 넣습니다. 비활성화 상태이므로 `thinking_budget`은 보내지 않습니다.

**Python으로 옮길 때** — 위 URL과 JSON 필드를 그대로 사용합니다. 아래 예제는 Python 3 표준 라이브러리만 사용합니다. curl과 별도로 한 번 더 호출합니다.

```python
import getpass
import json
import urllib.request

key = getpass.getpass("SiliconFlow API Key: ").strip()
body = {
    "model": "Qwen/Qwen3-8B",
    "messages": [
        {"role": "system", "content": "주차장 전화 상담원입니다. 매일 24시간 입출차 가능합니다. 이 정책만 근거로 한국어 한두 문장으로 답하세요."},
        {"role": "user", "content": "일요일 새벽 2시에도 출차할 수 있나요?"}
    ],
    "max_tokens": 128, "temperature": 0.4, "top_p": 0.8, "top_k": 20,
    "min_p": 0.0, "frequency_penalty": 0.0, "enable_thinking": False, "stream": False
}
req = urllib.request.Request(
    "https://api.siliconflow.com/v1/chat/completions",
    data=json.dumps(body).encode("utf-8"),
    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
)
with urllib.request.urlopen(req, timeout=125) as response:
    print(json.load(response)["choices"][0]["message"]["content"])
```

HTTP 401이면 글로벌 계정에서 발급한 키인지 확인하세요. HTTP 400 또는 422이면 응답의 오류 메시지와 모델 ID를 확인하고, HTTP 429이면 잠시 뒤 다시 실행하세요.

### 5.2 Callharu 자체 모델 API에 서명해서 요청하기

프로젝트 루트에서 실행합니다. 기본 HTTPS 모드는 발급된 `.home/model-api.key`가 필요합니다. 개발용 SSH 터널을 쓰는 경우에만 `$privateMode = $true`로 변경합니다. 이때는 터널이 열려 있고 `.home/private-voice/access.key`가 있어야 합니다. 포털의 8030 포트는 모델 추론 주소와 다릅니다.

```powershell
Set-Location D:\projects\callharu
$privateMode = $false
$base = 'https://<모델 API 주소>'
$keyPath = '.home/model-api.key'
if ($privateMode) {
    $base = 'http://127.0.0.1:33312'
    $keyPath = '.home/private-voice/access.key'
}
function Invoke-CallharuModel([string]$op, [hashtable]$data) {
    $key = [IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $keyPath -ErrorAction Stop).Path)
    if ($key.Length -ne 32) { throw '모델 API 키 파일을 확인하세요.' }
    $path = "/ai-dev/v1/$op"
    $ts = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds().ToString()
    $nonce = [Guid]::NewGuid().ToString('N')
    $json = ConvertTo-Json -InputObject $data -Depth 8 -Compress
    $utf8 = [Text.UTF8Encoding]::new($false)
    $mac = [Security.Cryptography.HMACSHA256]::new($key)
    $file = New-TemporaryFile
    try {
        $hash = $mac.ComputeHash($utf8.GetBytes("$ts`n$nonce`n$path`n$json"))
        $sig = [BitConverter]::ToString($hash).Replace('-','').ToLowerInvariant()
        [IO.File]::WriteAllText($file.FullName, $json, $utf8)
        curl.exe -sS --max-time 125 -X POST "$base$path" `
            -H "Content-Type: application/json" `
            -H "X-Callharu-Time: $ts" -H "X-Callharu-Nonce: $nonce" `
            -H "X-Callharu-Sign: $sig" --data-binary "@$($file.FullName)" `
            -w "`nHTTP %{http_code} | total %{time_total}s`n"
    } finally {
        $mac.Dispose()
        Remove-Item -LiteralPath $file.FullName
    }
}
Invoke-CallharuModel 'health' @{}
Invoke-CallharuModel 'complete' @{
    payload = @{
        messages = @(
            @{ role='system'; content='매일 24시간 입출차 가능한 주차장입니다. 한국어 한 문장으로 답하세요.' }
            @{ role='user'; content='일요일 새벽 2시에도 출차할 수 있나요?' }
        )
        temperature = 0.4
        max_tokens = 128
    }
}
```

상태 확인은 `{"value":"callharu-models-v1"}`, 상담 응답은 `{"value":"..."}` 형식입니다. 401이면 키와 PC 시각을 확인하고, 409이면 새 서명으로 다시 실행합니다. 429이면 진행 중인 요청이 끝난 뒤 재시도합니다.

**적용 범위** — [model_worker.py](../../scripts/start/local/model_worker.py#L38)는 `messages`, `grammar`, `temperature`, `max_tokens`만 전달하고 Thinking은 끕니다. 이 경로에서는 Top-P, Top-K, MinP, Frequency Penalty 변경 효과를 비교할 수 없습니다.

### 5.3 Callharu 자체 모델 API를 Python으로 호출하기

5.2의 curl은 연결 확인용입니다. 실제 연동에는 요청 서명과 응답 검증을 모두 수행하는 [model_client.py](../../scripts/start/local/model_client.py)를 사용합니다. 프로젝트 루트에서 실행하며 개발 터널 모드는 Python 실행 전에 PowerShell에서 `$env:CALLHARU_DEV_VOICE = '1'`을 설정합니다. 기본 HTTPS 모드에서는 이 변수를 해제합니다.

```python
import sys
sys.path.insert(0, "scripts")
from model_client import request

print(request("health", {}))
print(request("complete", {"payload": {
    "messages": [
        {"role": "system", "content": "매일 24시간 입출차 가능한 주차장입니다. 한국어 한 문장으로 답하세요."},
        {"role": "user", "content": "일요일 새벽 2시에도 출차할 수 있나요?"}
    ],
    "temperature": 0.4,
    "max_tokens": 128
}}))
```
