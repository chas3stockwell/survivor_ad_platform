from app.catalog import EPISODES, get_episode
from app.engine.policies import resolve_policy
from app.engine.simulate import simulate_episode
from app.engine.timing import collect_skipped_and_triggers, select_pod_duration
from app.models import PolicyOverrides


def test_three_episodes_cover_full_phase_arc():
    required = {
        "cold_open",
        "camp_life",
        "reward_challenge",
        "idol_hunt",
        "immunity_challenge",
        "pre_tribal",
        "tribal_council",
        "vote_reveal",
    }
    assert set(EPISODES) == {"ep1-marooning", "ep7-merge", "ep13-finale"}
    for episode in EPISODES.values():
        phases = {beat.phase for beat in episode.beats}
        assert required.issubset(phases)
        t = 0
        for beat in episode.beats:
            assert beat.start_sec == t
            assert 0 <= beat.narrative_tension <= 1
            assert 0 <= beat.viewer_churn_risk <= 1
            assert 0 <= beat.attention_index <= 1
            t = beat.end_sec
        assert episode.duration_sec >= 2400
        assert episode.candidate_cues
        assert episode.protected_moments


def test_protected_moments_never_receive_breaks():
    for episode_id in EPISODES:
        episode = get_episode(episode_id)
        protected = [(p["start_sec"], p["end_sec"]) for p in episode.protected_moments]
        for policy in ("max_yield", "balanced", "viewer_first"):
            result = simulate_episode(episode_id, policy)
            for br in result.breaks:
                for start, end in protected:
                    assert not (start <= br.timestamp_sec <= end), (
                        f"{policy} cut into protected window {start}-{end} at {br.timestamp_sec}"
                    )


def test_skipped_cues_include_explicit_reasons():
    result = simulate_episode("ep1-marooning", "balanced")
    assert result.skipped_cues
    reasons = " ".join(cue.reason for cue in result.skipped_cues)
    assert "Protected moment" in reasons
    assert any(
        token in reasons
        for token in ("Cooldown active", "Churn penalty exceeded yield", "Break fatigue")
    )


def test_pod_duration_short_at_high_attention_and_longer_on_transitions():
    episode = get_episode("ep1-marooning")
    policy = resolve_policy("balanced")
    high = next(b for b in episode.beats if b.cliffhanger_type == "photo_finish")
    duration, why = select_pod_duration(high, policy)
    assert duration == 30
    assert "Short pod" in why

    camp = next(b for b in episode.beats if b.break_candidate and b.phase == "camp_life")
    camp_dur, camp_why = select_pod_duration(camp, resolve_policy("max_yield"))
    assert camp_dur >= 60
    assert "pod" in camp_why.lower()


def test_custom_overrides_change_spacing_and_max_pod():
    tight = simulate_episode(
        "ep7-merge",
        "custom",
        PolicyOverrides(min_spacing_sec=180, max_pod_duration=60, yield_weight=1.6, churn_penalty=0.3),
    )
    loose = simulate_episode(
        "ep7-merge",
        "custom",
        PolicyOverrides(
            min_spacing_sec=600, max_pod_duration=30, yield_weight=0.5, churn_penalty=2.0
        ),
    )
    assert tight.kpis.break_count >= loose.kpis.break_count
    assert all(br.pod_duration_sec <= 60 for br in tight.breaks)
    assert all(br.pod_duration_sec <= 30 for br in loose.breaks)


def test_candidate_evaluation_tracks_fatigue_series():
    episode = get_episode("ep13-finale")
    triggers, skipped, series = collect_skipped_and_triggers(episode, resolve_policy("balanced"))
    assert triggers
    assert skipped
    assert series
    assert all(0 <= sample[1] <= 1 for sample in series)
