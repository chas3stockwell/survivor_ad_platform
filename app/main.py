"""FastAPI application: REST APIs and the PM command-center UI."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.catalog import get_episode, list_bidders, list_episodes
from app.engine.auction import AuctionContext, run_auction
from app.engine.simulate import compare_policies, simulate_episode
from app.models import (
    AuctionPlaygroundRequest,
    CompareRequest,
    SimulateRequest,
)

STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(
    title="Survivor Ad Platform",
    description=(
        "Scene-aware break timing, pod-duration optimization, and a sub-100ms "
        "OpenRTB-style auction that tells DSP bidders when and what duration to bid."
    ),
    version="1.0.0",
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "survivor-ad-platform"}


@app.get("/")
def dashboard() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/favicon.ico")
def favicon() -> FileResponse:
    return FileResponse(STATIC_DIR / "favicon.svg", media_type="image/svg+xml")


@app.get("/api/v1/episodes")
def api_list_episodes():
    return {"episodes": [ep.model_dump() for ep in list_episodes()]}


@app.get("/api/v1/episodes/{episode_id}")
def api_get_episode(episode_id: str):
    try:
        episode = get_episode(episode_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown episode: {episode_id}") from exc
    return episode.model_dump()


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
    return {"bidders": [b.model_dump() for b in list_bidders()]}
