"""Reproducible local benchmarks for auction, packing, simulate, and API payloads."""

from __future__ import annotations

import gzip
import json
import statistics
import time

from fastapi.testclient import TestClient

from app.catalog import list_bidders
from app.engine.auction import AuctionContext, run_auction
from app.engine.model import model_metrics
from app.engine.packing import PackCandidate, pack_pod
from app.engine.simulate import compare_policies, simulate_episode
from app.main import app


def _bench(fn, n: int = 40, warmup: int = 4) -> dict[str, float]:
    for _ in range(warmup):
        fn()
    times = []
    for _ in range(n):
        t0 = time.perf_counter()
        fn()
        times.append((time.perf_counter() - t0) * 1000.0)
    times.sort()
    return {
        "p50_ms": round(times[len(times) // 2], 3),
        "p95_ms": round(times[int(0.95 * (len(times) - 1))], 3),
        "mean_ms": round(statistics.mean(times), 3),
    }


def main() -> None:
    ctx = AuctionContext(
        episode_id="ep1-marooning",
        episode_phase="pre_tribal",
        tension_score=0.82,
        viewer_churn_risk=0.28,
        attention_index=0.86,
        break_fatigue=0.12,
        pod_duration_sec=90,
        cliffhanger_type="alliance_fracture",
        scene_context_tags=["strategy", "alliance"],
        timestamp_sec=1800,
        episode_duration_sec=2520,
    )
    candidates = []
    for bidder in list_bidders():
        for creative in bidder.creatives:
            candidates.append(
                PackCandidate(
                    bidder.bidder_id,
                    bidder.brand,
                    bidder.category,
                    creative.creative_id,
                    creative.name,
                    creative.duration_sec,
                    bidder.base_cpm,
                )
            )

    client = TestClient(app)
    sim = client.post("/api/v1/simulate", json={"episode_id": "ep1-marooning", "policy": "balanced"})
    cmp = client.post("/api/v1/compare", json={"episode_id": "ep13-finale"})
    report = {
        "auction_90s": _bench(lambda: run_auction(ctx), n=60),
        "pack_120": _bench(lambda: pack_pod(candidates, 120), n=60),
        "simulate_ep1": _bench(lambda: simulate_episode("ep1-marooning", "balanced"), n=16, warmup=2),
        "compare_ep13": _bench(lambda: compare_policies("ep13-finale"), n=8, warmup=1),
        "payload_simulate_bytes": len(sim.content),
        "payload_compare_bytes": len(cmp.content),
        "gzip_simulate_bytes": len(gzip.compress(sim.content, compresslevel=6)),
        "gzip_compare_bytes": len(gzip.compress(cmp.content, compresslevel=6)),
        "model": model_metrics(),
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
