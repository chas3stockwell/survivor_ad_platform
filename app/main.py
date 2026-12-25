"""FastAPI application: REST APIs and the PM command-center UI."""

from __future__ import annotations

import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from app import __version__
from app.catalog import get_episode, list_bidders, list_episodes
from app.engine.auction import AuctionContext, run_auction
from app.engine.model import load_models, model_metrics
from app.engine.simulate import compare_policies, simulate_episode
from app.models import (
    AuctionPlaygroundRequest,
    CompareRequest,
    SimulateRequest,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
_STARTED_AT = time.time()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    load_models()
    yield


app = FastAPI(
    title="Survivor Ad Platform",
    description=(
        "Scene-aware break timing, pod-duration optimization, and a sub-100ms "
        "OpenRTB-style auction that tells DSP bidders when and what duration to bid."
    ),
    version=__version__,
    lifespan=lifespan,
)


class TimingAndCacheMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        t0 = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        response.headers["X-Response-Time-Ms"] = f"{elapsed_ms:.2f}"
        path = request.url.path
        if path.startswith("/static/"):
            response.headers.setdefault("Cache-Control", "public, max-age=3600")
        elif path in {"/api/v1/episodes", "/api/v1/bidders"} or path.startswith("/api/v1/episodes/"):
            response.headers.setdefault("Cache-Control", "public, max-age=60")
        elif path in {"/health", "/ready"}:
            response.headers.setdefault("Cache-Control", "no-store")
        return response


app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(TimingAndCacheMiddleware)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Catalog payloads are immutable for the life of the process.
_EPISODE_LIST = {"episodes": [ep.model_dump() for ep in list_episodes()]}
_BIDDER_LIST = {"bidders": [b.model_dump() for b in list_bidders()]}
_EPISODE_DETAILS = {ep_id: get_episode(ep_id).model_dump() for ep_id in (
    "ep1-marooning",
    "ep7-merge",
    "ep13-finale",
)}


@app.get("/health")
def health() -> dict[str, str | float]:
    return {
        "status": "ok",
        "service": "survivor-ad-platform",
        "version": __version__,
        "uptime_sec": round(time.time() - _STARTED_AT, 3),
    }


@app.get("/ready")
def ready() -> dict[str, str]:
    load_models()
    return {"status": "ready", "service": "survivor-ad-platform"}


@app.get("/")
def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/favicon.ico")
def favicon() -> FileResponse:
    return FileResponse(STATIC_DIR / "favicon.svg", media_type="image/svg+xml")


@app.get("/api/v1/episodes")
def api_list_episodes():
    return _EPISODE_LIST


@app.get("/api/v1/episodes/{episode_id}")
def api_get_episode(episode_id: str):
    payload = _EPISODE_DETAILS.get(episode_id)
    if payload is None:
        raise HTTPException(status_code=404, detail=f"Unknown episode: {episode_id}")
    return payload


@app.post("/api/v1/simulate")
def api_simulate(body: SimulateRequest):
    try:
        result = simulate_episode(body.episode_id, body.policy, body.overrides)
    except KeyError as exc:
        raise HTTPException(
            status_code=404, detail=f"Unknown episode: {body.episode_id}"
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return result.model_dump()


@app.post("/api/v1/compare")
def api_compare(body: CompareRequest):
    try:
        result = compare_policies(body.episode_id, body.overrides)
    except KeyError as exc:
        raise HTTPException(
            status_code=404, detail=f"Unknown episode: {body.episode_id}"
        ) from exc
    return result.model_dump()


@app.post("/api/v1/auction/bid")
def api_auction_bid(body: AuctionPlaygroundRequest):
    try:
        episode = get_episode(body.episode_id)
        duration_sec = episode.duration_sec
    except KeyError:
        duration_sec = 2520
    ctx = AuctionContext(
        episode_id=body.episode_id,
        episode_phase=body.episode_phase,
        tension_score=body.tension_score,
        viewer_churn_risk=body.viewer_churn_risk,
        attention_index=body.attention_index,
        break_fatigue=body.break_fatigue,
        pod_duration_sec=body.pod_duration,
        cliffhanger_type=body.cliffhanger_type,
        scene_context_tags=body.scene_context_tags,
        brand_safety_tier=body.brand_safety_tier,
        bidfloor=body.bidfloor,
        timestamp_sec=0,
        episode_duration_sec=duration_sec,
    )
    return run_auction(ctx).model_dump()


@app.get("/api/v1/bidders")
def api_bidders():
    return _BIDDER_LIST


@app.get("/api/v1/model")
def api_model():
    return model_metrics()
