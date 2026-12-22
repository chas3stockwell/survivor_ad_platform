"""Pydantic schemas for episodes, policies, auctions, and API payloads."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

PolicyName = Literal["max_yield", "balanced", "viewer_first", "custom"]
PodDuration = Literal[30, 45, 60, 90, 120]
CreativeDuration = Literal[15, 30, 60]


class Beat(BaseModel):
    beat_id: str
    start_sec: int
    end_sec: int
    phase: str
    phase_label: str
    title: str
    narrative_tension: float = Field(ge=0, le=1)
    viewer_churn_risk: float = Field(ge=0, le=1)
    attention_index: float = Field(ge=0, le=1)
    cliffhanger_type: str
    scene_context_tags: list[str]
    protected_moment: bool = False
    lockout_reason: str | None = None
    break_candidate: bool = False
    brand_safety_tier: str = "standard"


class EpisodeSummary(BaseModel):
    episode_id: str
    title: str
    season_episode: str
    duration_sec: int
    logline: str
    phases: list[str]


class EpisodeDetail(EpisodeSummary):
    beats: list[Beat]
    protected_moments: list[dict[str, Any]]
    candidate_cues: list[dict[str, Any]]


class PolicyOverrides(BaseModel):
    yield_weight: float | None = Field(default=None, ge=0, le=3)
    churn_penalty: float | None = Field(default=None, ge=0, le=4)
    max_pod_duration: int | None = Field(default=None, ge=30, le=120)
    min_spacing_sec: int | None = Field(default=None, ge=60, le=900)
    lockout_strictness: float | None = Field(default=None, ge=0, le=1)
    trigger_threshold: float | None = Field(default=None, ge=0, le=2)
    duration_bias: float | None = Field(default=None, ge=-1.5, le=1.5)


class SimulateRequest(BaseModel):
    episode_id: str
    policy: PolicyName = "balanced"
    overrides: PolicyOverrides | None = None


class CompareRequest(BaseModel):
    episode_id: str
    overrides: PolicyOverrides | None = None


class AuctionPlaygroundRequest(BaseModel):
    episode_id: str = "ep1-marooning"
    episode_phase: str = "pre_tribal"
    tension_score: float = Field(default=0.78, ge=0, le=1)
    viewer_churn_risk: float = Field(default=0.32, ge=0, le=1)
    attention_index: float = Field(default=0.84, ge=0, le=1)
    break_fatigue: float = Field(default=0.18, ge=0, le=1)
    pod_duration: int = Field(default=60, ge=30, le=120)
    cliffhanger_type: str = "alliance_fracture"
    scene_context_tags: list[str] = Field(
        default_factory=lambda: ["strategy", "alliance", "whisper"]
    )
    brand_safety_tier: str = "standard"
    bidfloor: float | None = Field(default=None, ge=0)


class Creative(BaseModel):
    creative_id: str
    duration_sec: CreativeDuration
    name: str


class BidderProfile(BaseModel):
    bidder_id: str
    name: str
    dsp: str
    category: str
    brand: str
    creatives: list[Creative]
    base_cpm: float
    daily_budget_usd: float
    freq_cap_per_episode: int
    phase_weights: dict[str, float]
    tension_affinity: float
    duration_weights: dict[str, float]
    tag_affinities: dict[str, float]
    excluded_phases: list[str] = Field(default_factory=list)
    min_brand_safety: str = "standard"
    pacing_curve: str = "even"


class LatencyBreakdown(BaseModel):
    retrieval_ms: float
    scoring_ms: float
    auction_ms: float
    pod_packing_ms: float
    total_ms: float


class PackedAd(BaseModel):
    slotinpod: int
    bidder_id: str
    brand: str
    category: str
    creative_id: str
    creative_name: str
    duration_sec: int
    bid_cpm: float
    clearing_cpm: float
    revenue_usd: float


class BidRecord(BaseModel):
    bidder_id: str
    brand: str
    category: str
    creative_id: str | None = None
    duration_sec: int | None = None
    raw_bid_cpm: float | None = None
    adjusted_bid_cpm: float | None = None
    attention_boost: float | None = None
    context_boost: float | None = None
    pacing_multiplier: float | None = None
    freq_cap_status: str
    status: Literal["won", "lost", "filtered"]
    reason: str


class AuctionResult(BaseModel):
    auction_id: str
    bid_request: dict[str, Any]
    bids: list[BidRecord]
    packed_pod: list[PackedAd]
    pod_duration_sec: int
    filled_seconds: int
    fill_rate: float
    clearing_ecpm: float
    revenue_usd: float
    competitive_separation: bool
    latency: LatencyBreakdown


class BreakDecision(BaseModel):
    break_id: str
    timestamp_sec: int
    beat_id: str
    phase: str
    phase_label: str
    title: str
    pod_duration_sec: int
    rationale: str
    duration_rationale: str
    narrative_tension: float
    viewer_churn_risk: float
    break_fatigue: float
    attention_index: float
    cliffhanger_type: str
    scene_context_tags: list[str]
    net_score: float
    auction: AuctionResult


class SkippedCue(BaseModel):
    timestamp_sec: int
    beat_id: str
    phase: str
    title: str
    reason: str
    narrative_tension: float
    viewer_churn_risk: float
    break_fatigue: float


class TimelinePoint(BaseModel):
    t: int
    phase: str
    narrative_tension: float
    viewer_churn_risk: float
    break_fatigue: float
    attention_index: float
    clearing_ecpm: float | None = None
    pod_duration_sec: int | None = None


class SimulationKPIs(BaseModel):
    total_revenue_usd: float
    avg_ecpm: float
    total_ad_seconds: int
    break_count: int
    predicted_retention_pct: float
    predicted_churn_pct: float
    pod_fill_rate: float
    p95_auction_latency_ms: float
    skipped_cue_count: int
    avg_pod_duration_sec: float


class SimulationResult(BaseModel):
    episode_id: str
    episode_title: str
    policy: str
    policy_params: dict[str, float]
    duration_sec: int
    beats: list[Beat]
    timeline: list[TimelinePoint]
    breaks: list[BreakDecision]
    skipped_cues: list[SkippedCue]
    kpis: SimulationKPIs


class CompareResult(BaseModel):
    episode_id: str
    episode_title: str
    policies: dict[str, SimulationResult]
