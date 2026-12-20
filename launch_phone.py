"""Run the phone service on this PC, port 8017, as the server runs it (start-phone.cmd).

For calls KAT sends to /phone-dev/stream (Open-Answerly-DevPhone.cmd). Settings already in the
environment win; otherwise the Naver voice keys come from this PC's own key file and the KAT
signing secret from data/kat-secret (one line, whsec_..., not in Git).
"""
import json
import os
from pathlib import Path
import uvicorn

HERE = Path(__file__).resolve().parent
SECRET = HERE / "data" / "kat-secret"


def prepare():
    keys = Path.home() / ".pickin" / "config.json"
    if not os.getenv("NAVER_CLOVA_CLIENT_ID") and keys.exists():
        cfg = json.loads(keys.read_text(encoding="utf-8-sig"))
        if cfg.get("naverTtsApiKeyId") and cfg.get("naverTtsApiKey"):
            os.environ["NAVER_CLOVA_CLIENT_ID"] = cfg["naverTtsApiKeyId"]
            os.environ["NAVER_CLOVA_CLIENT_SECRET"] = cfg["naverTtsApiKey"]
    if not os.getenv("CG_KAT_SECRET") and not os.getenv("CG_KAT_SECRET_FILE") and SECRET.exists():
        os.environ["CG_KAT_SECRET_FILE"] = str(SECRET)
    print("Naver voice keys:", "found" if os.getenv("NAVER_CLOVA_CLIENT_ID") else "MISSING (calls have no voice)", flush=True)
    print("KAT signing secret:", "found" if os.getenv("CG_KAT_SECRET") or os.getenv("CG_KAT_SECRET_FILE")
          else f"MISSING (every call is refused). Put it in {SECRET}", flush=True)


if __name__ == "__main__":
    prepare()
    uvicorn.run("phone_server:app", host="127.0.0.1", port=8017)
