"""CLOVA Voice adapter. Credentials remain in the server environment."""
import base64
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def configured():
    return bool(os.getenv("NAVER_CLOVA_CLIENT_ID") and os.getenv("NAVER_CLOVA_CLIENT_SECRET"))


def speak(text, speed=1.05):
    if not configured():
        raise RuntimeError("네이버 TTS 인증키가 설정되지 않았습니다.")
    clova_speed = max(-5, min(10, round((1 / speed - 1) * 10)))
    body = urlencode({"speaker": "nara", "text": text, "format": "wav", "speed": clova_speed}).encode("utf-8")
    request = Request("https://naveropenapi.apigw.ntruss.com/tts-premium/v1/tts", data=body, headers={
        "X-NCP-APIGW-API-KEY-ID": os.environ["NAVER_CLOVA_CLIENT_ID"],
        "X-NCP-APIGW-API-KEY": os.environ["NAVER_CLOVA_CLIENT_SECRET"],
        "Content-Type": "application/x-www-form-urlencoded",
    })
    with urlopen(request, timeout=15) as response:
        audio = response.read()
    if not audio.startswith(b"RIFF") or audio[8:12] != b"WAVE":
        raise RuntimeError("네이버 TTS가 유효한 WAV를 반환하지 않았습니다.")
    return base64.b64encode(audio).decode("ascii")
