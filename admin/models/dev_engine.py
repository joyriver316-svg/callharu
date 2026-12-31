"""Development server only: lends this server's models to a developer's local portal.

The local portal (scripts/start/local/local_portal.py) has no models of its own. Over an SSH tunnel it
reaches the Unix socket opened here and sends signed requests (scripts/start/local/model_api.py). The shop's
data, the questions and the answers stay in the local code; only the model work is done here.
Nothing is opened on the network, and the socket and its key are readable by this account only.

Off unless CALLHARU_ENV is dev and CALLHARU_DEV_ENGINE names a folder (infra/compose.dev.yaml).
Production sets neither. Design: docs/callharu-api-test/local-engine.md.
"""
import importlib.util
import json
import logging
import os
from pathlib import Path
import socketserver
import threading

log = logging.getLogger("uvicorn.error")


def operations(portal):
    """What the socket answers: complete, audio and the extra ones (listen, demo)."""
    from fastapi import HTTPException

    def complete(payload):
        if not isinstance(payload, dict) or not isinstance(payload.get("messages"), list):
            raise ValueError()
        args = {k: payload[k] for k in ("messages", "grammar", "temperature", "max_tokens") if k in payload}
        args["max_tokens"] = min(384, max(1, int(args.get("max_tokens", 160))))
        args["chat_template_kwargs"] = {"enable_thinking": False}
        return portal.speech._complete(args)

    def audio(text, voice, speed):
        if (not isinstance(text, str) or not 1 <= len(text) <= 1500 or not isinstance(voice, str)
                or isinstance(speed, bool) or not isinstance(speed, (int, float)) or not 0.8 <= speed <= 1.3):
            raise ValueError()
        with portal.engine():
            return portal.speech.audio(text, voice, speed)

    def public(fn):
        # Only the parts that need no shop: a request marked personal would read this server's data.
        def call(req):
            if req.get("personal") is not False:
                raise ValueError()
            try:
                return json.dumps(fn(req), ensure_ascii=False)
            except HTTPException as error:
                if error.status_code == 422:
                    raise ValueError() from error
                raise
        return call

    return complete, audio, dict(listen=public(portal.recognize), demo=public(lambda data: portal.speak(None, data)))


def install(portal):
    """Open the socket when this is the development server. True when it is open."""
    folder = os.getenv("CALLHARU_DEV_ENGINE")
    if (os.getenv("CALLHARU_ENV") or "").strip().lower() != "dev" or not folder:
        return False
    if not hasattr(socketserver, "UnixStreamServer"):
        return False
    spec = importlib.util.spec_from_file_location(
        "callharu_model_api", Path(__file__).resolve().parents[2] / "scripts/start/local/model_api.py")
    api = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api)

    folder = Path(folder)
    folder.mkdir(mode=0o700, exist_ok=True)
    os.chmod(folder, 0o700)
    key = folder / "access.key"
    if not key.exists():
        # Made here once and never shown. The developer's PC copies it over SSH (scripts/start/local/dev_maria.py).
        fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, os.urandom(32))
        finally:
            os.close(fd)
    secret = key.read_bytes()
    if len(secret) != 32:
        raise RuntimeError("Invalid development engine key")
    path = folder / "api.sock"
    if path.is_socket():
        path.unlink()   # left by the container that ran before this one

    class Server(socketserver.UnixStreamServer):
        def handle_error(self, *args):
            pass

    complete, audio, extra = operations(portal)
    server = Server(str(path), api.handler(secret, complete, audio, extra))
    os.chmod(path, 0o600)
    threading.Thread(target=server.serve_forever, daemon=True, name="dev-engine").start()
    log.info("Development engine socket is open for the local portal")
    return True
