"""Prints this PC's Naver voice keys for scripts\setup\Setup-Callharu-Server.cmd to pipe to the server over SSH."""
import json
from pathlib import Path

cfg = json.loads((Path.home() / ".pickin" / "config.json").read_text(encoding="utf-8-sig"))
if cfg.get("naverTtsApiKeyId") and cfg.get("naverTtsApiKey"):
    print("ID=" + cfg["naverTtsApiKeyId"])
    print("KEY=" + cfg["naverTtsApiKey"])
