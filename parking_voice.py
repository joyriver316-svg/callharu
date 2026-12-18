"""Persistent Windows speech synthesizer. Never caches samples or phrases."""
import atexit
import base64
import os
from pathlib import Path
import shutil
import subprocess
import threading
import numpy as np

_lock=threading.Lock()
_worker=None
_disabled=False

def close():
    global _worker
    if _worker is not None:
        _worker.stdin.close()
        try:
            _worker.wait(timeout=1)
        except subprocess.TimeoutExpired:
            _worker.kill()
            _worker.wait()
        _worker.stdout.close()
        _worker=None

atexit.register(close)

def start():
    global _worker,_disabled
    if _disabled or os.name!="nt":
        return False
    with _lock:
        if _worker is None:
            try:
                _worker=subprocess.Popen([shutil.which("pwsh") or "powershell.exe",
                    "-NoProfile","-NonInteractive","-File",str(Path(__file__).with_suffix(".ps1"))],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                    creationflags=subprocess.CREATE_NO_WINDOW)
                if _worker.stdout.readline().strip()!=b"ready":
                    raise OSError("Korean SAPI not available")
            except OSError:
                _disabled=True
                close()
                return False
        return True

def speak(text):
    global _disabled
    with _lock:
        if _disabled or _worker is None:
            return None
        try:
            _worker.stdin.write(base64.b64encode(text.replace("AI","인공지능").encode("utf8"))+b"\n")
            _worker.stdin.flush()
            pcm=np.frombuffer(base64.b64decode(_worker.stdout.readline().strip(),validate=True),dtype="<i2")
            voiced=np.flatnonzero(abs(pcm)>170)
            if len(voiced):
                return pcm[max(0,voiced[0]-240):voiced[-1]+720].tobytes()
        except (ValueError,OSError):
            pass
        _disabled=True
        close()
        return None


