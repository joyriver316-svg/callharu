"""The whole Callharu program: the public page (home/), the customer portal (portal/), the
management pages (admin/) and the phone line (phone/), started as one service on port 8017."""
import logging
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from shared.config import env_badge, hosts
from admin.policies import policy_center

ADMIN = Path(__file__).resolve().parents[1] / "admin"
log = logging.getLogger("uvicorn.error")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
policy_center.install(app, True, page_path="/admin/policies")


def local_models():
    """Start the local models when they are installed. True when loading began."""
    import sys
    if sys.platform == "win32":
        return False
    try:
        from shared.setup_models import ASR_PATH, TTS_PATH
        from shared.setup_policy import SERVER, SMALL_MODEL
        from admin.monitoring import stream_calls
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


# Files the management pages load, served by the labs in the full application.
@app.get("/sidebar.js")
def sidebar():
    return FileResponse(ADMIN / "console_tools.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@app.get("/feature-help.js")
def feature_help():
    return FileResponse(ADMIN / "feature-help.js", media_type="text/javascript")


@app.get("/PretendardVariable.woff2")
def font():
    return FileResponse(ADMIN.parent / "shared/assets/fonts/PretendardVariable.woff2", media_type="font/woff2")


def customer_portal():
    """The customer portal on the same address: /, /app, /leads and /api. Whatever the
    management pages above do not answer goes to it, with its own request checks."""
    from app import callharu_portal as portal
    from app import shop_service
    from admin import server_console
    server_console.install(app, portal, shop_service.install(portal))
    from service import release_api
    release_api.install(app, server_console.staff)
    running = portal.lifespan(portal.app)   # a mounted application is not started for us

    async def start():
        await running.__aenter__()

    async def stop():
        await running.__aexit__(None, None, None)
    app.router.add_event_handler("startup", start)
    app.router.add_event_handler("shutdown", stop)
    app.mount("", portal.app)
    try:
        from admin.models import dev_engine
        dev_engine.install(portal)   # development server only: lends the models to a local portal
    except Exception:
        log.exception("The development engine socket could not be opened")


customer_portal()   # last: routes are tried in order
env_badge.install(app)   # a developer's own machine only: says localhost on every page
app.add_middleware(hosts.Gate)   # each address serves its own pages only, when the server names them
