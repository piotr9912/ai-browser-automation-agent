import asyncio
import base64
import os
import re
import secrets
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import parse_qs

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from . import agent, domain, portal, store

STATIC = Path(__file__).parent / "static"
KEY = secrets.token_urlsafe(32)
gate = threading.Lock()


@asynccontextmanager
async def startup(app):
    store.init()
    yield


app = FastAPI(lifespan=startup, docs_url=None, redoc_url=None, openapi_url=None)
app.state.port = 8012
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.middleware("http")
async def local(request: Request, call_next):
    h = request.headers
    port = app.state.port
    host = h.get("host")
    if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
        return JSONResponse({"detail": "Local only"}, 403)
    if request.url.path != "/" and (
        h.get("origin") not in (None, "http://" + host)
        or h.get("sec-fetch-site") == "cross-site"
    ):
        return JSONResponse({"detail": "Local origin required"}, 403)
    if request.method == "POST":
        size = h.get("content-length", "")
        if not size.isdecimal() or len(size) > 6 or int(size) > 345000:
            return JSONResponse({"detail": "Limit XLSX: 250 KB"}, 413)
        if request.url.path != "/desk/save" and h.get("x-relay-key") != KEY:
            return JSONResponse({"detail": "Odśwież stronę."}, 403)
    res = await call_next(request)
    res.headers["Cache-Control"] = "no-store"
    res.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; form-action 'self'; base-uri 'none'"
    )
    return res


@app.exception_handler(store.Conflict)
async def conflict(request, exc):
    return JSONResponse({"detail": str(exc)}, 409)


@app.get("/")
def home():
    return FileResponse(STATIC / "index.html")


@app.get("/desk")
def desk():
    with store.tx() as db:
        records = db.execute(
            "SELECT trade,owner,version FROM assignments ORDER BY trade"
        ).fetchall()
    return HTMLResponse(portal.registry(False, 1, records))


@app.get("/bank")
def bank(page: int = 1):
    if page not in (1, 2):
        raise HTTPException(404)
    return HTMLResponse(portal.registry(True, page))


@app.get("/desk/export")
def export():
    return Response(
        domain.csv_text([domain.FIELDS] + domain.DESK),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=desk.csv"},
    )


@app.get("/desk/form/{trade}")
def form(trade: str):
    if not re.fullmatch("FX-[0-9]{3}", trade):
        raise HTTPException(404)
    return HTMLResponse(portal.form(trade))


@app.post("/desk/save")
async def save(request: Request):
    try:
        values = parse_qs(
            (await request.body()).decode(), strict_parsing=True, max_num_fields=3
        )
        submitted = {k: v[0] for k, v in values.items()}
    except ValueError:
        raise HTTPException(400, "Invalid form")
    store.transition(
        request.headers.get("x-plan", ""),
        "Saved",
        request.headers.get("x-grant"),
        submitted,
    )
    return HTMLResponse(portal.page("Assignment saved", "<p>Local simulation only</p>"))


@app.get("/example.xlsx")
def xlsx():
    return Response(
        domain.template(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=assignment.xlsx"},
    )


@app.get("/api/info")
def info():
    with store.tx() as db:
        assignments = db.execute(
            "SELECT trade,owner,note,version FROM assignments ORDER BY trade"
        ).fetchall()
    return dict(
        key=KEY,
        history=store.history(),
        assignments=assignments,
        commands={k: v[0] for k, v in agent.COMMANDS.items()},
        model=bool(os.getenv("RELAY_MODEL")),
    )


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Run(Body):
    command: str = Field(min_length=1, max_length=180)
    workbook: str | None = None
    summary: StrictBool = False


class Decision(Body):
    id: str
    approve: StrictBool


def execute(fn):
    if not gate.acquire(blocking=False):
        raise HTTPException(409, "Agent zajęty. Spróbuj za chwilę.")
    try:
        factory = asyncio.ProactorEventLoop if sys.platform == "win32" else None
        with asyncio.Runner(loop_factory=factory) as runner:
            return runner.run(fn())
    except store.Conflict:
        raise
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        print("Browser failure:", type(exc).__name__, str(exc)[:240], flush=True)
        raise HTTPException(
            503,
            "Sprawdź instalację Chromium i dziennik operacji. Odśwież widok przed kolejną próbą.",
        )
    finally:
        gate.release()


def base():
    return f"http://127.0.0.1:{app.state.port}"


@app.post("/api/run")
def run(body: Run):
    async def work():
        mode = agent.intent(body.command)
        fields = None
        if mode == "form":
            try:
                raw = (
                    domain.template()
                    if body.workbook is None
                    else base64.b64decode(body.workbook, validate=True)
                )
                fields = domain.parse(raw)
            except Exception:
                raise ValueError("Sprawdź XLSX. Wymagany jeden rekord według wzoru.")
        result = await agent.browse(base(), mode, fields)
        if body.summary:
            await agent.narrative(result)
        return result

    return execute(work)


@app.post("/api/decision")
def decide(body: Decision):
    async def work():
        data, cap = store.transition(body.id, "Approve" if body.approve else "Cancel")
        if not body.approve:
            return {"saved": False}
        return await agent.browse(base(), "form", data, (body.id, cap))

    return execute(work)
