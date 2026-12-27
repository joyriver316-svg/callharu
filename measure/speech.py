"""Synthetic caller speech for the reference calls (stage0-plan decision 2: general questions).

The sentences are read by the Korean voice that ships with Windows and kept as WAV files in
measure/audio/, which git ignores: they are made again from the suite when missing. A read
sentence is cleaner than a real caller, so recognition from it flatters the recognizer; the
endpoint and short-answer cases need recorded people instead.
"""
import audioop
import hashlib
import json
import subprocess
import tempfile
import wave
from pathlib import Path

HERE = Path(__file__).parent
FOLDER = HERE / "audio"
QUIET = 300       # below this a 16-bit sample counts as silence when trimming


def path(text):
    return FOLDER / ("heami-" + hashlib.sha1(text.encode()).hexdigest()[:16] + ".wav")


def ensure(texts):
    missing = [dict(file=str(path(t)), text=t) for t in dict.fromkeys(texts) if t and not path(t).exists()]
    if not missing:
        return
    FOLDER.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        listing = Path(folder) / "list.json"
        listing.write_text(json.dumps(missing, ensure_ascii=False), encoding="utf-8")
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "heami.ps1"),
                        "-List", str(listing)], check=True)


def pcm(text):
    """8 kHz 16-bit mono with the silence before and after the sentence removed, so the last
    frame sent is the end of the speech to within one frame."""
    with wave.open(str(path(text))) as w:
        raw = w.readframes(w.getnframes())
        if w.getsampwidth() != 2:
            raise ValueError("expected 16-bit audio")
        if w.getnchannels() == 2:
            raw = audioop.tomono(raw, 2, .5, .5)
        raw = audioop.ratecv(raw, 2, 1, w.getframerate(), 8000, None)[0]
    step = 160   # 10 ms
    loud = [i for i in range(0, len(raw) - step, step) if audioop.max(raw[i:i + step], 2) > QUIET]
    return raw[loud[0]:loud[-1] + step] if loud else b""
