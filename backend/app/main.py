"""AegisX API.

RESEARCH PROTOTYPE. It must not be used to authorise or block real money, and
every response that could be mistaken for a production decision says so.
"""
from __future__ import annotations

import logging
import time
import uuid

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import SessionLocal, init_db
from .routers import auth, conversations, meta, payments, simulate

logging.basicConfig(
    level=logging.INFO,
    format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}',
)
log = logging.getLogger("aegisx")

s = settings()

app = FastAPI(
    title="AegisX API",
    version="0.1.0",
    description=(
        "Privacy-preserving cross-channel scam interception. **Research "
        "prototype** -- it does not protect real money.\n\n"
        "The handset scores the conversation locally and sends only "
        "`{score, tactics, timing}`. `POST /api/conversations/envelope` has no "
        "transcript field, by design."
    ),
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

# Restricted CORS. The v0 prototype used allow_origins=["*"] with credentials,
# which is both insecure and rejected by browsers.
app.add_middleware(
    CORSMiddleware,
    allow_origins=s.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    t0 = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled error rid=%s path=%s", rid, request.url.path)
        return JSONResponse(status_code=500,
                            content={"detail": "internal error", "request_id": rid})
    ms = (time.perf_counter() - t0) * 1000
    response.headers["x-request-id"] = rid
    response.headers["x-response-time-ms"] = f"{ms:.1f}"
    # Conservative headers; the API serves JSON only.
    response.headers["x-content-type-options"] = "nosniff"
    response.headers["referrer-policy"] = "no-referrer"
    log.info("%s %s -> %s in %.1fms rid=%s", request.method, request.url.path,
             response.status_code, ms, rid)
    return response


for r in (auth.router, payments.router, conversations.router, simulate.router, meta.router):
    app.include_router(r)


@app.on_event("startup")
def startup() -> None:
    init_db()
    warn = s.validate_production()
    if warn:
        log.warning("configuration warnings: %s", warn)
    if s.seed_demo_data:
        db = SessionLocal()
        try:
            from .seed import seed_if_empty
            created = seed_if_empty(db)
            if any(created.values()):
                log.info("seeded demo data: %s", created)
        finally:
            db.close()
    # Warm the model so the first real request is not the slow one.
    try:
        from .scoring import load_bundle, load_text_detector
        load_bundle(); load_text_detector()
        log.info("models loaded")
    except Exception as e:
        log.warning("models not loaded: %s -- run scripts/05_train_production_model.py", e)


@app.get("/api")
def root() -> dict:
    return {
        "name": "AegisX API", "version": "0.1.0",
        "disclaimer": "RESEARCH PROTOTYPE. Does not protect real money.",
        "docs": "/api/docs",
    }


# ---------------------------------------------------------------- static site
#
# In production one process serves both the API and the built frontend, so the
# whole prototype is one URL. That removes the two failure modes that broke the
# v0 prototype -- a port hardcoded in two places, and CORS between them -- and
# free hosting tiers give you one web process in any case.
#
# In development this block does nothing: Vite serves the frontend on 5173 and
# proxies /api here, which keeps hot reload.
_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

# The caching contract for a single-page app, which has exactly two kinds of
# file and opposite rules for each.
#
# Vite fingerprints every asset (index-DHfi8E-K.js), so an asset's URL changes
# whenever its bytes do and it can be cached forever. index.html is the
# opposite: its URL never changes but its contents name those fingerprints, so
# a cached copy points at assets that the next deploy DELETES -- the visitor
# gets a white screen, not merely an old design.
#
# This was shipped without any Cache-Control at all, which leaves browsers to
# apply heuristic caching. Observed in practice: a redeploy went live and the
# browser kept serving the previous page.
_IMMUTABLE = "public, max-age=31536000, immutable"
_NO_STORE_HTML = "no-cache"  # may cache, MUST revalidate before use


class _ImmutableStatic(StaticFiles):
    """Static files whose names already carry a content hash."""

    def file_response(self, *args, **kwargs):  # type: ignore[override]
        resp = super().file_response(*args, **kwargs)
        resp.headers["Cache-Control"] = _IMMUTABLE
        return resp


if _DIST.is_dir():
    app.mount("/assets", _ImmutableStatic(directory=_DIST / "assets"), name="assets")

    if (_DIST / "models").is_dir():
        # The browser model is ~2 MB and its filename is NOT hashed, so it
        # must revalidate: shipping a retrained detector has to reach people
        # who already loaded the old one. ETag makes that cheap -- a 304 is
        # a few hundred bytes.
        app.mount("/models", StaticFiles(directory=_DIST / "models"), name="models")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        """Serve the SPA, letting real files win.

        The catch-all is registered last so every API route already matched.
        An unknown /api/* path must still 404 as JSON rather than silently
        returning the HTML shell -- a frontend that receives HTML where it
        expected JSON fails in a way that is very hard to read.
        """
        if full_path.startswith("api/"):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "no such endpoint")
        candidate = (_DIST / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(_DIST):
            return FileResponse(candidate)
        # Every unknown path renders the shell, so this is the entry document
        # for every route. It must always be revalidated.
        return FileResponse(
            _DIST / "index.html",
            headers={"Cache-Control": _NO_STORE_HTML},
        )
else:
    log.info("frontend/dist not present; serving API only (run: cd frontend && npm run build)")
