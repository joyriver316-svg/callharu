"""Phone service for a shared server: policy centre, call history and the phone lines.

The comparison labs and the local speech and language models are left out, so this starts with
requirements-server.txt alone. Run it behind a proxy that exposes only kat_phone.PATH; the
management pages answer on a local address (policy_access), reached through an SSH tunnel.

  python -m uvicorn phone_server:app --host 0.0.0.0 --port 8017
"""
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
import policy_center

HERE = Path(__file__).parent
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
policy_center.install(app, True)


@app.get("/")
def home():
    return RedirectResponse("/policies")


# Files the management pages load, served by the labs in the full application.
for name, file, kind in (("sidebar.js", "sidebar.js", "text/javascript"),
                         ("feature-help.js", "feature-help.js", "text/javascript"),
                         ("PretendardVariable.woff2", "web/fonts/PretendardVariable.woff2", "font/woff2")):
    app.get("/" + name)(lambda file=file, kind=kind: FileResponse(HERE / file, media_type=kind))
