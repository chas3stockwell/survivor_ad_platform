"""Sub-100ms Survivor auction: retrieval, scoring, packing, clearing prices."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

from app.catalog import BIDDERS
from app.engine.model import predict_completion
from app.engine.packing import PackCandidate, competitive_separation_ok, pack_pod
from app.models import (
    AuctionResult,
    BidderProfile,
    BidRecord,
    LatencyBreakdown,
    PackedAd,
)

BRAND_SAFETY_RANK = {"open": 0, "standard": 1, "restricted": 2}
MODELED_CONCURRENT_VIEWERS = 1_000_000


@dataclass
class AuctionContext:
    episode_id: str
    episode_phase: str
    tension_score: float
    viewer_churn_risk: float
    attention_index: float
    break_fatigue: float
    pod_duration_sec: int
    cliffhanger_type: str
    scene_context_tags: list[str]
    brand_safety_tier: str = "standard"
    bidfloor: float | None = None
    timestamp_sec: int = 0
    episode_duration_sec: int = 2520
    completion_rate: float | None = None


@dataclass
class SessionState:
    impressions: dict[str, int] = field(default_factory=dict)
    spend_usd: dict[str, float] = field(default_factory=dict)

    def record(self, bidder_id: str, revenue_usd: float) -> None:
        self.impressions[bidder_id] = self.impressions.get(bidder_id, 0) + 1
        self.spend_usd[bidder_id] = self.spend_usd.get(bidder_id, 0.0) + revenue_usd


def predicted_completion_rate(ctx: AuctionContext) -> float:
    return predict_completion(
        attention_index=ctx.attention_index,
        viewer_churn_risk=ctx.viewer_churn_risk,
        break_fatigue=ctx.break_fatigue,
        tension_score=ctx.tension_score,
        pod_duration_sec=ctx.pod_duration_sec,
        episode_phase=ctx.episode_phase,
        cliffhanger_type=ctx.cliffhanger_type,
    )


def recommended_durations(ctx: AuctionContext) -> list[int]:
    if ctx.attention_index >= 0.9 or ctx.tension_score >= 0.9:
        return [15, 30]
    if ctx.pod_duration_sec <= 45:
        return [15, 30]
    return [15, 30, 60]


def dynamic_floor(ctx: AuctionContext) -> float:
    if ctx.bidfloor is not None:
        return round(ctx.bidfloor, 2)
    floor = 6.5 + 7.5 * ctx.tension_score + 3.5 * ctx.attention_index - 2.8 * ctx.break_fatigue
    if ctx.episode_phase in {"pre_tribal", "tribal_council", "vote_reveal"}:
        floor += 1.8
    if ctx.episode_phase == "camp_life":
        floor -= 1.2
    return round(max(4.0, floor), 2)


def build_bid_request(ctx: AuctionContext, auction_id: str, floor: float) -> dict:
    max_creative = 60 if ctx.pod_duration_sec >= 60 else 30
    min_creative = 15
    completion = predicted_completion_rate(ctx)
    return {
        "id": auction_id,
        "at": 1,
        "tmax": 100,
        "cur": ["USD"],
        "imp": [
            {
                "id": "1",
                "video": {
                    "mimes": ["video/mp4", "video/webm"],
                    "minduration": min_creative,
                    "maxduration": max_creative,
                    "protocols": [2, 3, 5, 6],
                    "w": 1920,
                    "h": 1080,
                    "startdelay": -1,
                    "placement": 1,
                    "linearity": 1,
                    "skip": 0,
                    "poddur": ctx.pod_duration_sec,
                    "maxseq": max(1, ctx.pod_duration_sec // 15),
                    "podid": f"pod-{auction_id}",
                    "slotinpod": 0,
                    "mincpmpersec": round(floor / 30.0, 4),
                },
                "bidfloor": floor,
                "bidfloorcur": "USD",
                "secure": 1,
            }
        ],
        "app": {
            "id": "survivor-stream",
            "name": "Survivor Stream",
            "content": {
                "id": ctx.episode_id,
                "title": ctx.episode_id,
                "genre": "reality",
                "len": ctx.episode_duration_sec,
                "livestream": 0,
            },
        },
        "device": {"ua": "SurvivorAdPlatform/1.0", "devicetype": 3},
        "ext": {
            "survivor": {
                "episode_id": ctx.episode_id,
                "episode_phase": ctx.episode_phase,
                "tension_score": round(ctx.tension_score, 4),
                "cliffhanger_type": ctx.cliffhanger_type,
                "predicted_completion_rate": completion,
                "predicted_churn_risk": round(ctx.viewer_churn_risk, 4),
                "break_fatigue": round(ctx.break_fatigue, 4),
                "brand_safety_tier": ctx.brand_safety_tier,
                "scene_context_tags": list(ctx.scene_context_tags),
                "recommended_durations_sec": recommended_durations(ctx),
                "attention_index": round(ctx.attention_index, 4),
                "timestamp_sec": ctx.timestamp_sec,
            }
        },
    }


def _pacing_multiplier(bidder: BidderProfile, state: SessionState, progress: float) -> float:
    spent = state.spend_usd.get(bidder.bidder_id, 0.0)
    curve = {
        "even": progress,
        "evening": min(1.0, progress**1.35),
        "afternoon": min(1.0, 0.35 + 0.65 * progress),
    }.get(bidder.pacing_curve, progress)
    expected = bidder.daily_budget_usd * max(0.08, curve)
    if spent > expected * 1.12:
        return 0.62
    if spent < expected * 0.82:
        return 1.18
    return 1.0


def _context_boost(bidder: BidderProfile, ctx: AuctionContext) -> float:
    boost = 1.0
    for tag in ctx.scene_context_tags:
        boost += bidder.tag_affinities.get(tag, 0.0)
    return boost


def _score_creative(
    bidder: BidderProfile,
    duration: int,
    ctx: AuctionContext,
    pacing: float,
) -> tuple[float, float, float]:
    phase_w = bidder.phase_weights.get(ctx.episode_phase, 1.0)
    tension_w = 1.0 + bidder.tension_affinity * (ctx.tension_score - 0.5)
    duration_w = bidder.duration_weights.get(str(duration), 1.0)
    attention_boost = 0.72 + 0.55 * ctx.attention_index
    context_boost = _context_boost(bidder, ctx)
    fatigue_w = 1.0 - 0.22 * ctx.break_fatigue
    completion = ctx.completion_rate if ctx.completion_rate is not None else predicted_completion_rate(ctx)
    raw = bidder.base_cpm * phase_w * tension_w * duration_w * completion
    adjusted = raw * attention_boost * context_boost * fatigue_w * pacing
    return round(raw, 4), round(adjusted, 4), round(attention_boost, 4)


def _eligible_creatives(
    bidder: BidderProfile, ctx: AuctionContext, max_duration: int, min_duration: int
) -> list:
    return [
        c
        for c in bidder.creatives
        if min_duration <= c.duration_sec <= max_duration and c.duration_sec <= ctx.pod_duration_sec
    ]


def run_auction(ctx: AuctionContext, state: SessionState | None = None) -> AuctionResult:
    """Execute the request-path auction and return OpenRTB-style artifacts."""
    state = state or SessionState()
    t0 = time.perf_counter()
    auction_id = uuid.uuid4().hex[:12]
    if ctx.completion_rate is None:
        ctx.completion_rate = predicted_completion_rate(ctx)
    floor = dynamic_floor(ctx)
    bid_request = build_bid_request(ctx, auction_id, floor)
    video = bid_request["imp"][0]["video"]
    min_dur = int(video["minduration"])
    max_dur = int(video["maxduration"])
    progress = 0.0
    if ctx.episode_duration_sec:
        progress = min(1.0, ctx.timestamp_sec / ctx.episode_duration_sec)

    # --- retrieval & brand-safety filtering ---
    retrieved: list[tuple[BidderProfile, list]] = []
    records: list[BidRecord] = []
    for bidder in BIDDERS:
        if ctx.episode_phase in bidder.excluded_phases:
            records.append(
                BidRecord(
                    bidder_id=bidder.bidder_id,
                    brand=bidder.brand,
                    category=bidder.category,
                    freq_cap_status="n/a",
                    status="filtered",
                    reason=f"Category exclusion: {bidder.category} blocked in {ctx.episode_phase}",
                )
            )
            continue
        if BRAND_SAFETY_RANK.get(ctx.brand_safety_tier, 1) > BRAND_SAFETY_RANK.get(
            bidder.min_brand_safety, 1
        ):
            records.append(
                BidRecord(
                    bidder_id=bidder.bidder_id,
                    brand=bidder.brand,
                    category=bidder.category,
                    freq_cap_status="n/a",
                    status="filtered",
                    reason="Brand-safety tier exceeds bidder policy",
                )
            )
            continue
        creatives = _eligible_creatives(bidder, ctx, max_dur, min_dur)
        if not creatives:
            records.append(
                BidRecord(
                    bidder_id=bidder.bidder_id,
                    brand=bidder.brand,
                    category=bidder.category,
                    freq_cap_status="ok",
                    status="filtered",
                    reason="No creative fits pod duration / OpenRTB minduration-maxduration",
                )
            )
            continue
        retrieved.append((bidder, creatives))
    t_retrieval = time.perf_counter()

    # --- scoring, frequency capping, pacing ---
    scored: list[PackCandidate] = []
    scored_meta: dict[str, dict] = {}
    for bidder, creatives in retrieved:
        seen = state.impressions.get(bidder.bidder_id, 0)
        if seen >= bidder.freq_cap_per_episode:
            records.append(
                BidRecord(
                    bidder_id=bidder.bidder_id,
                    brand=bidder.brand,
                    category=bidder.category,
                    freq_cap_status="capped",
                    status="filtered",
                    reason=f"Frequency cap reached ({seen}/{bidder.freq_cap_per_episode})",
                )
            )
            continue
        pacing = _pacing_multiplier(bidder, state, progress)
        best: PackCandidate | None = None
        best_meta: dict | None = None
        for creative in creatives:
            raw, adjusted, attention_boost = _score_creative(
                bidder, creative.duration_sec, ctx, pacing
            )
            context_boost = _context_boost(bidder, ctx)
            if adjusted < floor:
                continue
            cand = PackCandidate(
                bidder_id=bidder.bidder_id,
                brand=bidder.brand,
                category=bidder.category,
                creative_id=creative.creative_id,
                creative_name=creative.name,
                duration_sec=creative.duration_sec,
                bid_cpm=adjusted,
            )
            meta = {
                "raw": raw,
                "adjusted": adjusted,
                "attention_boost": attention_boost,
                "context_boost": round(context_boost, 4),
                "pacing": pacing,
                "duration": creative.duration_sec,
                "creative_id": creative.creative_id,
            }
            if best is None or cand.value > best.value:
                best = cand
                best_meta = meta
        if best is None or best_meta is None:
            records.append(
                BidRecord(
                    bidder_id=bidder.bidder_id,
                    brand=bidder.brand,
                    category=bidder.category,
                    freq_cap_status="ok",
                    pacing_multiplier=pacing,
                    status="filtered",
                    reason=f"All creatives below floor eCPM ${floor:.2f}",
                )
            )
            continue
        scored.append(best)
        scored_meta[bidder.bidder_id] = best_meta
    t_scoring = time.perf_counter()

    # --- auction ranking ---
    ranked = sorted(scored, key=lambda c: c.bid_cpm, reverse=True)
    t_auction = time.perf_counter()

    # --- duration-aware pod packing ---
    packed = pack_pod(ranked, ctx.pod_duration_sec)
    winners = {c.bidder_id for c in packed}
    packed_ads: list[PackedAd] = []
    revenue = 0.0
    filled = 0
    for slot, cand in enumerate(packed, start=1):
        clearing = _clearing_price(cand, ranked, packed, floor)
        slot_rev = (clearing / 1000.0) * MODELED_CONCURRENT_VIEWERS * (cand.duration_sec / 30.0)
        packed_ads.append(
            PackedAd(
                slotinpod=slot,
                bidder_id=cand.bidder_id,
                brand=cand.brand,
                category=cand.category,
                creative_id=cand.creative_id,
                creative_name=cand.creative_name,
                duration_sec=cand.duration_sec,
                bid_cpm=round(cand.bid_cpm, 4),
                clearing_cpm=clearing,
                revenue_usd=round(slot_rev, 4),
            )
        )
        revenue += slot_rev
        filled += cand.duration_sec
        state.record(cand.bidder_id, slot_rev)
    t_pack = time.perf_counter()

    for cand in ranked:
        meta = scored_meta[cand.bidder_id]
        won = cand.bidder_id in winners
        records.append(
            BidRecord(
                bidder_id=cand.bidder_id,
                brand=cand.brand,
                category=cand.category,
                creative_id=cand.creative_id,
                duration_sec=cand.duration_sec,
                raw_bid_cpm=meta["raw"],
                adjusted_bid_cpm=meta["adjusted"],
                attention_boost=meta["attention_boost"],
                context_boost=meta["context_boost"],
                pacing_multiplier=meta["pacing"],
                freq_cap_status="ok",
                status="won" if won else "lost",
                reason=(
                    "Won packed slot"
                    if won
                    else "Lost pod packing (yield, duration fit, or competitive separation)"
                ),
            )
        )

    fill_rate = filled / ctx.pod_duration_sec if ctx.pod_duration_sec else 0.0
    if packed_ads:
        weighted = sum(ad.clearing_cpm * ad.duration_sec for ad in packed_ads)
        clearing_ecpm = weighted / max(1, filled)
    else:
        clearing_ecpm = 0.0

    latency = LatencyBreakdown(
        retrieval_ms=round((t_retrieval - t0) * 1000, 3),
        scoring_ms=round((t_scoring - t_retrieval) * 1000, 3),
        auction_ms=round((t_auction - t_scoring) * 1000, 3),
        pod_packing_ms=round((t_pack - t_auction) * 1000, 3),
        total_ms=round((t_pack - t0) * 1000, 3),
    )
    return AuctionResult(
        auction_id=auction_id,
        bid_request=bid_request,
        bids=records,
        packed_pod=packed_ads,
        pod_duration_sec=ctx.pod_duration_sec,
        filled_seconds=filled,
        fill_rate=round(fill_rate, 4),
        clearing_ecpm=round(clearing_ecpm, 4),
        revenue_usd=round(revenue, 4),
        competitive_separation=competitive_separation_ok(packed),
        latency=latency,
    )


def _clearing_price(
    winner: PackCandidate,
    ranked: list[PackCandidate],
    packed: list[PackCandidate],
    floor: float,
) -> float:
    """Second-price clear against the best legal replacement, never below the floor."""
    packed_ids = {c.bidder_id for c in packed}
    other_cats = {c.category for c in packed if c.bidder_id != winner.bidder_id}
    legal_losing = [
        c.bid_cpm
        for c in ranked
        if c.bidder_id not in packed_ids and c.category not in other_cats
    ]
    if legal_losing:
        clearing = max(floor, max(legal_losing))
    else:
        clearing = max(floor, winner.bid_cpm * 0.92)
    return round(min(winner.bid_cpm, clearing), 4)
