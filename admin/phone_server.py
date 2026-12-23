"""Phone service for a shared server: policy centre, call history and the phone lines.

The comparison labs are left out. The local speech and language models are loaded when their
files are in .models (infra/install.sh downloads them); without them the service still answers
the phone with Naver speech. Run it behind a proxy that exposes only kat_phone.PATH; the
management pages answer on a local address (policy_access), reached through an SSH tunnel.

  python -m uvicorn admin.phone_server:app --host 0.0.0.0 --port 8017
"""
import logging
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from admin import policy_center

HERE = Path(__file__).parent
log = logging.getLogger("uvicorn.error")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
policy_center.install(app, True)


def local_models():
    """Start the local models when they are installed. True when loading began."""
    try:
        from shared.setup_models import ASR_PATH, TTS_PATH
        from shared.setup_policy import SERVER, SMALL_MODEL
        from admin import stream_calls
    except ImportError as error:
        log.info("Local models are not used: %s", error)
        return False
    missing = [p.name for p in (ASR_PATH / "tokens.txt", TTS_PATH / "onnx", SERVER, SMALL_MODEL) if not p.exists()]
    if missing:
        log.info("Local models are not used. Not installed: %s", ", ".join(missing))
        return False
    stream_calls.load_models(app)

    async def report():
        def done(name):
            def check(task):
                if not task.cancelled() and task.exception():
                    log.error("%s could not be loaded", name, exc_info=task.exception())
                elif not task.cancelled():
                    log.info("%s is ready", name)
            return check
        app.state.voice_ready.add_done_callback(done("Local speech models"))
        app.state.reasoner.add_done_callback(done("Local policy language model"))
    app.router.add_event_handler("startup", report)
    return True


local_models()


@app.get("/")
def home():
    return RedirectResponse("/app")   # the customer portal; the management pages are at /admin


# Files the management pages load, served by the labs in the full application.
for name, file, kind in (("sidebar.js", "sidebar.js", "text/javascript"),
                         ("feature-help.js", "feature-help.js", "text/javascript"),
                         ("PretendardVariable.woff2", "../web/fonts/PretendardVariable.woff2", "font/woff2")):
    app.get("/" + name)(lambda file=file, kind=kind: FileResponse(HERE / file, media_type=kind))


def customer_portal():
    """The customer portal on the same address: /portal, /app, /leads and /api. Whatever the
    management pages above do not answer goes to it, with its own request checks."""
    from portal import answerly_portal as portal
    from portal import shop_service
    shop_service.install(portal)
    running = portal.lifespan(portal.app)   # a mounted application is not started for us

    async def start():
        await running.__aenter__()

    async def stop():
        await running.__aexit__(None, None, None)
    app.router.add_event_handler("startup", start)
    app.router.add_event_handler("shutdown", stop)
    app.mount("", portal.app)


customer_portal()   # last: routes are tried in order
