"""Put a suite and its caller speech into one file that can be piped to the server.

  python -m measure.pack measure/suites/salon-store.json out/salon-store.bundle.json

The server's container has no writable disk and the speech files are not in git, so a
reference run there takes everything it needs from standard input (measure.live, measure.store).
The bundle holds the suite, each sentence as 8 kHz 16-bit PCM, and the commit it was packed from.
"""
import base64
import json
import sys
import time
from pathlib import Path

from measure import speech
from measure.replay import commit, sentences


def pack(suite):
    wanted = sentences(suite)
    speech.ensure(wanted)
    return dict(suite=suite, commit=commit(), packed=time.strftime("%Y-%m-%d %H:%M:%S"),
                audio={text: base64.b64encode(speech.pcm(text)).decode() for text in wanted})


if __name__ == "__main__":
    source, out = sys.argv[1:3]
    bundle = pack(json.loads(Path(source).read_text(encoding="utf-8")))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(bundle), encoding="ascii")   # plain ASCII: safe through any shell pipe
    seconds = sum(len(base64.b64decode(a)) for a in bundle["audio"].values()) / 16000
    print("wrote %s: %d cases, %d sentences, %.0f s of speech, commit %s" % (
        out, len(bundle["suite"]["cases"]), len(bundle["audio"]), seconds, bundle["commit"]))
