"""AegisX API.

RESEARCH PROTOTYPE. It must not be used to authorise or block real money, and
every response that could be mistaken for a production decision says so.
"""
from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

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
