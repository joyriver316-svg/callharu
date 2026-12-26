"""Runs inside a temporary, offline Linux container. No portal or DB imports."""
import base64
import io
import json
import os
from pathlib import Path
import re
import sys
import signal
import wave
from urllib.request import Request, urlopen


def run(serve=None):
    if sys.platform != 'linux' or os.getenv('CALLHARU_MODEL_ONLY') != '1':
        raise SystemExit('Requires the isolated server container')
    # Native model libraries may print to stdout. Reserve a separate descriptor for replies.
    replies = os.fdopen(os.dup(1), 'w', encoding='utf8')
    os.dup2(2, 1)
    def send(obj):
        print(json.dumps(obj, ensure_ascii=False), file=replies, flush=True)
    from shared import setup_policy as policy
    from shared.setup_models import TTS_PATH
    from supertonic import TTS
    import numpy as np

    # Keep llama.cpp logs in the private tmpfs, never in the shared model mount.
    binary = Path('/tmp/llama-server')
    binary.symlink_to(policy.SERVER)
    policy.SERVER = binary
    os.environ['CALLBOT_POLICY_MODEL'] = 'small'
    model = policy.LocalModel(startup_timeout=110)
    try:
        tts = TTS(model_dir=TTS_PATH, auto_download=False, intra_op_num_threads=2)
        def complete(payload):
            if not isinstance(payload, dict) or not isinstance(payload.get('messages'), list):
                raise ValueError()
            args = {k:payload[k] for k in ('messages','grammar','temperature','max_tokens') if k in payload}
            args['max_tokens'] = min(384, max(1, int(args.get('max_tokens', 160))))
            args['chat_template_kwargs'] = {'enable_thinking':False}
            request = Request(model.url+'/v1/chat/completions', json.dumps(args).encode(),
                              {'Authorization':'Bearer '+model.token,'Content-Type':'application/json'})
            with urlopen(request,timeout=90) as response:
                return json.load(response)['choices'][0]['message']['content'].strip()

        def audio(text, voice, speed):
            if voice not in ('F1','F2','M1') or not 0.8 <= speed <= 1.3 or not 1 <= len(text) <= 1500:
                raise ValueError()
            text = re.sub(r'(?<=\d),(?=\d{3}(?:,|\D|$))','',text)
            text = re.sub(r'(?<=\d)\s*%','퍼센트',text)
            pcm, _ = tts.synthesize(text, voice_style=tts.get_voice_style(voice), lang='ko',
                                    speed=speed, total_steps=5)
            buf=io.BytesIO()
            with wave.open(buf,'wb') as w:
                w.setparams((1,2,tts.sample_rate,0,'NONE',''))
                w.writeframes((np.clip(np.asarray(pcm),-1,1)*32767).astype('<i2').tobytes())
            return base64.b64encode(buf.getvalue()).decode('ascii')

        if not complete({'messages':[{'role':'user','content':'안녕'}],'max_tokens':8}):
            raise RuntimeError('Generator self-test failed')
        if len(audio('안녕하세요.', 'F1', 1.0)) < 512:
            raise RuntimeError('Voice self-test failed')
        if serve is not None:
            return serve(complete,audio)
        send({'ready':'callharu-models-v1'})
        while True:
            signal.alarm(1200)
            raw=sys.stdin.buffer.readline(131074)
            signal.alarm(0)
            if not raw or not raw.endswith(b'\n'):
                break
            try:
                req=json.loads(raw)
                if req['op']=='complete':
                    value=complete(req['payload'])
                elif req['op']=='audio':
                    value=audio(req['text'],req['voice'],req['speed'])
                else:
                    raise ValueError()
                send({'value':value})
            except Exception:
                send({'error':'inference failed'})
    finally:
        model.close()


if __name__ == '__main__':
    run()
