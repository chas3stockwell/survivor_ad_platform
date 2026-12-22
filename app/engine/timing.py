"""Scene-aware break trigger and pod-duration optimizer."""

from __future__ import annotations

from dataclasses import dataclass

from app.engine.policies import POD_DURATIONS, PolicyParams, lockout_buffer_sec
from app.models import Beat, EpisodeDetail, SkippedCue

HIGH_STAKES_CLIFFS = {
    "photo_finish",
    "vote_reveal",
    "idol_reveal",
    "idol_play",
    "fire_making",
    "winner_reveal",
    "torch_snuff",
    "physical_shock",
}


@dataclass
class CueEvaluation:
    trigger: bool
    pod_duration_sec: int | None
    reason: str
    duration_rationale: str
    net_score: float
    fatigue: float


def decay_fatigue(fatigue: float, elapsed_sec: int) -> float:
    if elapsed_sec <= 0:
        return fatigue
    decayed = fatigue * (0.5 ** (elapsed_sec / 210.0))
    return max(0.0, decayed)


def bump_fatigue(fatigue: float, pod_duration_sec: int) -> float:
    return min(1.0, fatigue + 0.16 + pod_duration_sec / 420.0)


def _protected_overlap(episode: EpisodeDetail, timestamp: int, buffer: int) -> Beat | None:
    window_start = timestamp - buffer
    window_end = timestamp + max(8, buffer // 3)
    for beat in episode.beats:
        if not beat.protected_moment:
            continue
        if beat.end_sec >= window_start and beat.start_sec <= window_end:
            return beat
    return None


def select_pod_duration(beat: Beat, policy: PolicyParams) -> tuple[int, str]:
    allowed = [d for d in POD_DURATIONS if d <= policy.max_pod_duration]
    if not allowed:
        allowed = [30]

    high_attention = (
        beat.cliffhanger_type in HIGH_STAKES_CLIFFS
        or beat.attention_index >= 0.88
        or beat.narrative_tension >= 0.88
    )
    natural_transition = beat.phase in {"camp_life", "reward_challenge"} and (
        beat.viewer_churn_risk <= 0.32 and beat.attention_index <= 0.82
    )

    if high_attention:
        base = 30
        why = (
            f"Short pod: high attention ({beat.attention_index:.2f}) / "
            f"{beat.cliffhanger_type} cliffhanger; longer pods spike churn"
        )
    elif beat.viewer_churn_risk >= 0.28 or beat.attention_index >= 0.80:
        base = 45
        why = "Mid-length pod: elevated churn or attention favors a tighter break"
    elif natural_transition:
        base = 90 if 90 in allowed else 60
        why = "Longer pod: natural post-scene transition with lower churn risk"
    else:
        base = 60
        why = "Standard 60s pod: balanced attention and transition quality"

    if policy.duration_bias >= 0.6:
        longer = [d for d in allowed if d > base]
        if longer:
            base = longer[0]
            why += f"; {policy.name} bias lengthens the pod"
    elif policy.duration_bias <= -0.6:
        shorter = [d for d in allowed if d < base]
        if shorter:
            base = shorter[-1]
            why += f"; {policy.name} bias shortens the pod"

    chosen = max((d for d in allowed if d <= base), default=allowed[0])
    if chosen != base and base not in allowed:
        why += f"; capped at policy max {policy.max_pod_duration}s"
    return chosen, why


def score_break(beat: Beat, duration: int, fatigue: float, policy: PolicyParams) -> float:
    expected_yield = (duration / 30.0) * (
        7.5 + 9.0 * beat.narrative_tension + 3.5 * beat.attention_index
    )
    churn_cost = (
        policy.churn_penalty
        * beat.viewer_churn_risk
        * (duration / 30.0)
        * (0.55 + 0.45 * beat.attention_index)
        * 12.0
    )
    fatigue_cost = 6.5 * fatigue * (duration / 30.0)
    interrupt_cost = 3.2 * beat.attention_index * (duration / 60.0)
    return policy.yield_weight * expected_yield - churn_cost - fatigue_cost - interrupt_cost


def evaluate_cue(
    episode: EpisodeDetail,
    beat: Beat,
    *,
    fatigue: float,
    last_break_sec: int | None,
    policy: PolicyParams,
) -> CueEvaluation:
    timestamp = beat.end_sec
    buffer = lockout_buffer_sec(policy.lockout_strictness)

    if beat.protected_moment:
        reason = f"Protected moment: {beat.lockout_reason or beat.title}"
        return CueEvaluation(False, None, reason, "", 0.0, fatigue)

    locked = _protected_overlap(episode, timestamp, buffer)
    if locked is not None:
        reason = f"Protected moment: {locked.lockout_reason or locked.title}"
        return CueEvaluation(False, None, reason, "", 0.0, fatigue)

    if last_break_sec is not None and (timestamp - last_break_sec) < policy.min_spacing_sec:
        waited = timestamp - last_break_sec
        reason = (
            f"Cooldown active: {waited}s since last break "
            f"(min spacing {policy.min_spacing_sec}s)"
        )
        return CueEvaluation(False, None, reason, "", 0.0, fatigue)

    if fatigue >= policy.fatigue_threshold:
        reason = f"Break fatigue {fatigue:.2f} exceeds policy threshold {policy.fatigue_threshold:.2f}"
        return CueEvaluation(False, None, reason, "", 0.0, fatigue)

    duration, duration_why = select_pod_duration(beat, policy)
    net = score_break(beat, duration, fatigue, policy)
    if net < policy.trigger_threshold:
        reason = (
            f"Churn penalty exceeded yield: net score {net:.2f} "
            f"< threshold {policy.trigger_threshold:.2f}"
        )
        return CueEvaluation(False, duration, reason, duration_why, net, fatigue)

    reason = (
        f"Triggered {duration}s pod at {beat.phase_label}: "
        f"tension {beat.narrative_tension:.2f}, churn {beat.viewer_churn_risk:.2f}, "
        f"net score {net:.2f}"
    )
    return CueEvaluation(True, duration, reason, duration_why, net, fatigue)


def collect_skipped_and_triggers(
    episode: EpisodeDetail, policy: PolicyParams
) -> tuple[list[tuple[Beat, CueEvaluation, float]], list[SkippedCue], list[tuple[int, float]]]:
    """Walk the episode, returning trigger decisions, skipped cues, and fatigue samples."""
    fatigue = 0.0
    last_break: int | None = None
    last_t = 0
    triggers: list[tuple[Beat, CueEvaluation, float]] = []
    skipped: list[SkippedCue] = []
    fatigue_series: list[tuple[int, float]] = []

    for beat in episode.beats:
        fatigue = decay_fatigue(fatigue, beat.start_sec - last_t)
        last_t = beat.start_sec
        fatigue_series.append((beat.start_sec, round(fatigue, 4)))

        if beat.protected_moment and not beat.break_candidate:
            skipped.append(
                SkippedCue(
                    timestamp_sec=beat.start_sec,
                    beat_id=beat.beat_id,
                    phase=beat.phase,
                    title=beat.title,
                    reason=f"Protected moment: {beat.lockout_reason or beat.title}",
                    narrative_tension=beat.narrative_tension,
                    viewer_churn_risk=beat.viewer_churn_risk,
                    break_fatigue=round(fatigue, 4),
                )
            )

        if not beat.break_candidate:
            last_t = beat.end_sec
            fatigue = decay_fatigue(fatigue, beat.end_sec - beat.start_sec)
            continue

        fatigue = decay_fatigue(fatigue, beat.end_sec - beat.start_sec)
        last_t = beat.end_sec
        decision = evaluate_cue(
            episode, beat, fatigue=fatigue, last_break_sec=last_break, policy=policy
        )
        if decision.trigger and decision.pod_duration_sec is not None:
            triggers.append((beat, decision, fatigue))
            last_break = beat.end_sec
            fatigue = bump_fatigue(fatigue, decision.pod_duration_sec)
        else:
            skipped.append(
                SkippedCue(
                    timestamp_sec=beat.end_sec,
                    beat_id=beat.beat_id,
                    phase=beat.phase,
                    title=beat.title,
                    reason=decision.reason,
                    narrative_tension=beat.narrative_tension,
                    viewer_churn_risk=beat.viewer_churn_risk,
                    break_fatigue=round(fatigue, 4),
                )
            )
        fatigue_series.append((beat.end_sec, round(fatigue, 4)))

    return triggers, skipped, fatigue_series
