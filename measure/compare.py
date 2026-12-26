"""Check that two replay reports show the same behaviour.

  python -m measure.compare measure/baselines/parking-doc@3816659.json new.json

Compared: every sentence the synthesizer was asked to read, in order, and the saved call (turn
texts, evidence, transfer reason, state). Times are not compared. Exit code 1 on a difference.
"""
import json
import sys
from pathlib import Path

from measure.replay import behaviour


def differences(old, new):
    a, b = behaviour(old), behaviour(new)
    out = []
    if [r["id"] for r in a] != [r["id"] for r in b]:
        return ["the two reports hold different cases"]
    for x, y in zip(a, b):
        for key in ("spoken", "saved"):
            if x[key] != y[key]:
                out.append("%s: %s differs\n  before: %s\n  after:  %s" % (
                    x["id"], key, json.dumps(x[key], ensure_ascii=False), json.dumps(y[key], ensure_ascii=False)))
    return out


if __name__ == "__main__":
    old, new = (json.loads(Path(p).read_text(encoding="utf-8")) for p in sys.argv[1:3])
    found = differences(old, new)
    print("\n".join(found) if found else "same behaviour: %d calls (%s -> %s)" % (len(old["results"]), old["commit"], new["commit"]))
    sys.exit(1 if found else 0)
