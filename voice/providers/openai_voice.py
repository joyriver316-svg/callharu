"""OpenAI's speech for the trial call (core/calls/callback.py, engine llm): its recognizer and its voice.

OPENAI_API_KEY is the one key, the same that answers as the large model. The models and the
voice can be named in CG_OPENAI_STT, CG_OPENAI_TTS and CG_OPENAI_VOICE.
"""
import audioop
import http.client
import io
import json
import os
import uuid
import wave

HOST = 'api.openai.com'


def configured():
    return bool(os.getenv('OPENAI_API_KEY', '').strip())


def ask(path, body, kind, timeout=15):
    conn = http.client.HTTPSConnection(HOST, timeout=timeout)
    try:
        conn.request('POST', path, body, {'Authorization': 'Bearer ' + os.environ['OPENAI_API_KEY'].strip(), 'Content-Type': kind})
        response = conn.getresponse()
        status, raw = response.status, response.read()
    finally:
        conn.close()
    if status != 200:
        raise RuntimeError(f'OpenAI speech answered HTTP {status}')   # never the body
    return raw


def speak(text):
    """The words as 8 kHz 16-bit mono PCM, the rate the phone line carries. OpenAI sends 24 kHz."""
    pcm = ask('/v1/audio/speech', json.dumps(dict(
        model=os.getenv('CG_OPENAI_TTS', 'gpt-4o-mini-tts'), voice=os.getenv('CG_OPENAI_VOICE', 'coral'),
        input=text, response_format='pcm')).encode(), 'application/json')
    return audioop.ratecv(pcm[:len(pcm) // 2 * 2], 2, 1, 24000, 8000, None)[0]


def transcribe(pcm, rate=24000):
    """OpenAI's words for this sound, as it writes them."""
    sound = io.BytesIO()
    with wave.open(sound, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    edge = uuid.uuid4().hex
    fields = dict(model=os.getenv('CG_OPENAI_STT', 'gpt-4o-mini-transcribe'), language='ko', response_format='json')
    body = b''.join(f'--{edge}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode() for name, value in fields.items())
    body += (f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="speech.wav"\r\n'
             'Content-Type: audio/wav\r\n\r\n').encode() + sound.getvalue() + f'\r\n--{edge}--\r\n'.encode()
    return json.loads(ask('/v1/audio/transcriptions', body, 'multipart/form-data; boundary=' + edge)).get('text', '')
