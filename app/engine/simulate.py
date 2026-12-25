"""Episode simulation: break timing, auctions, KPIs, and policy comparison."""

from __future__ import annotations

from app.catalog import get_episode
from app.engine.auction import AuctionContext, SessionState, run_auction
from app.engine.model import predict_break_churn_drop
from app.engine.policies import PolicyParams, resolve_policy
from app.engine.timing import bump_fatigue, collect_skipped_and_triggers, decay_fatigue
from app.models import (
    BreakDecision,
    CompareResult,
    PolicyOverrides,
    SimulationKPIs,
    SimulationResult,
    TimelinePoint,
)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * pct
    lo = int(rank)
    hi = min(lo + 1, len(ordered) - 1)
    frac = rank - lo
    return ordered[lo] * (1 - frac) + ordered[hi] * frac


def _retention(breaks: list[BreakDecision]) -> tuple[float, float]:
    retention = 100.0
    for br in breaks:
        drop = 100.0 * predict_break_churn_drop(
            attention_index=br.attention_index,
            viewer_churn_risk=br.viewer_churn_risk,
            break_fatigue=br.break_fatigue,
            tension_score=br.narrative_tension,
            pod_duration_sec=br.pod_duration_sec,
            episode_phase=br.phase,
            cliffhanger_type=br.cliffhanger_type,
        )
        retention -= drop
    retention = max(55.0, min(99.5, retention))
    return round(retention, 2), round(100.0 - retention, 2)


def simulate_episode(
    episode_id: str,
    policy_name: str = "balanced",
    overrides: PolicyOverrides | None = None,
) -> SimulationResult:
    episode = get_episode(episode_id)
    policy: PolicyParams = resolve_policy(policy_name, overrides)
    triggers, skipped, _fatigue_series = collect_skipped_and_triggers(episode, policy)

    state = SessionState()
    breaks: list[BreakDecision] = []
    latencies: list[float] = []
    break_by_time: dict[int, BreakDecision] = {}

    for idx, (beat, decision, fatigue) in enumerate(triggers, start=1):
        duration = decision.pod_duration_sec or 30
        ctx = AuctionContext(
            episode_id=episode.episode_id,
            episode_phase=beat.phase,
            tension_score=beat.narrative_tension,
            viewer_churn_risk=beat.viewer_churn_risk,
            attention_index=beat.attention_index,
            break_fatigue=fatigue,
            pod_duration_sec=duration,
            cliffhanger_type=beat.cliffhanger_type,
            scene_context_tags=beat.scene_context_tags,
            brand_safety_tier=beat.brand_safety_tier,
            timestamp_sec=beat.end_sec,
            episode_duration_sec=episode.duration_sec,
        )
        auction = run_auction(ctx, state)
        latencies.append(auction.latency.total_ms)
        br = BreakDecision(
            break_id=f"{episode.episode_id}-brk-{idx:02d}",
            timestamp_sec=beat.end_sec,
            beat_id=beat.beat_id,
            phase=beat.phase,
            phase_label=beat.phase_label,
            title=beat.title,
            pod_duration_sec=duration,
            rationale=decision.reason,
            duration_rationale=decision.duration_rationale,
            narrative_tension=beat.narrative_tension,
            viewer_churn_risk=beat.viewer_churn_risk,
            break_fatigue=round(fatigue, 4),
            attention_index=beat.attention_index,
            cliffhanger_type=beat.cliffhanger_type,
            scene_context_tags=beat.scene_context_tags,
            net_score=round(decision.net_score, 3),
            auction=auction,
        )
        breaks.append(br)
        break_by_time[beat.end_sec] = br

    timeline: list[TimelinePoint] = []
    fatigue = 0.0
    last_t = 0
    triggered_times = {br.timestamp_sec: br for br in breaks}
    for beat in episode.beats:
        fatigue = decay_fatigue(fatigue, beat.start_sec - last_t)
        point_break = triggered_times.get(beat.end_sec)
        timeline.append(
            TimelinePoint(
                t=beat.start_sec,
                phase=beat.phase,
                narrative_tension=beat.narrative_tension,
                viewer_churn_risk=beat.viewer_churn_risk,
                break_fatigue=round(fatigue, 4),
                attention_index=beat.attention_index,
                clearing_ecpm=point_break.auction.clearing_ecpm if point_break else None,
                pod_duration_sec=point_break.pod_duration_sec if point_break else None,
            )
        )
        last_t = beat.end_sec
        if point_break:
            fatigue = bump_fatigue(fatigue, point_break.pod_duration_sec)

    total_revenue = sum(br.auction.revenue_usd for br in breaks)
    total_ad_seconds = sum(br.pod_duration_sec for br in breaks)
    filled = sum(br.auction.filled_seconds for br in breaks)
    fill_rate = (filled / total_ad_seconds) if total_ad_seconds else 0.0
    if breaks:
        avg_ecpm = sum(br.auction.clearing_ecpm for br in breaks) / len(breaks)
        avg_pod = total_ad_seconds / len(breaks)
    else:
        avg_ecpm = 0.0
        avg_pod = 0.0
    retention, churn = _retention(breaks)

    kpis = SimulationKPIs(
        total_revenue_usd=round(total_revenue, 2),
        avg_ecpm=round(avg_ecpm, 2),
        total_ad_seconds=total_ad_seconds,
        break_count=len(breaks),
        predicted_retention_pct=retention,
        predicted_churn_pct=churn,
        pod_fill_rate=round(fill_rate, 4),
        p95_auction_latency_ms=round(_percentile(latencies, 0.95), 3),
        skipped_cue_count=len(skipped),
        avg_pod_duration_sec=round(avg_pod, 2),
    )
    return SimulationResult(
        episode_id=episode.episode_id,
        episode_title=episode.title,
        policy=policy.name,
        policy_params=policy.as_dict(),
        duration_sec=episode.duration_sec,
        beats=episode.beats,
        timeline=timeline,
        breaks=breaks,
        skipped_cues=skipped,
        kpis=kpis,
    )


def compare_policies(
    episode_id: str, overrides: PolicyOverrides | None = None
) -> CompareResult:
    episode = get_episode(episode_id)
    policies = {
        name: simulate_episode(episode_id, name, overrides)
        for name in ("max_yield", "balanced", "viewer_first")
    }
    return CompareResult(
        episode_id=episode.episode_id,
        episode_title=episode.title,
        policies=policies,
    )
