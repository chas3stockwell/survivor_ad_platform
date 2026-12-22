from app.catalog import list_bidders
from app.engine.auction import AuctionContext, SessionState, run_auction


def _ctx(**kwargs) -> AuctionContext:
    base = dict(
        episode_id="ep1-marooning",
        episode_phase="pre_tribal",
        tension_score=0.82,
        viewer_churn_risk=0.28,
        attention_index=0.86,
        break_fatigue=0.12,
        pod_duration_sec=60,
        cliffhanger_type="alliance_fracture",
        scene_context_tags=["strategy", "alliance"],
        brand_safety_tier="standard",
        timestamp_sec=1800,
        episode_duration_sec=2520,
    )
    base.update(kwargs)
    return AuctionContext(**base)


def test_bidder_roster_has_realistic_profiles():
    bidders = list_bidders()
    assert 10 <= len(bidders) <= 14
    categories = {b.category for b in bidders}
    assert {"outdoor", "snacks", "auto", "travel", "streaming", "insurance"}.issubset(categories)
    for bidder in bidders:
        assert bidder.creatives
        assert all(c.duration_sec in {15, 30, 60} for c in bidder.creatives)
        assert bidder.freq_cap_per_episode >= 1
        assert bidder.daily_budget_usd > 0


def test_openrtb_bid_request_exposes_poddur_and_survivor_ext():
    result = run_auction(_ctx())
    req = result.bid_request
    video = req["imp"][0]["video"]
    survivor = req["ext"]["survivor"]
    assert video["poddur"] == 60
    assert video["minduration"] == 15
    assert video["maxduration"] == 60
    assert "slotinpod" in video
    assert req["imp"][0]["bidfloor"] > 0
    for key in (
        "episode_phase",
        "tension_score",
        "cliffhanger_type",
        "predicted_completion_rate",
        "predicted_churn_risk",
        "break_fatigue",
        "brand_safety_tier",
        "scene_context_tags",
        "recommended_durations_sec",
    ):
        assert key in survivor
    assert survivor["episode_phase"] == "pre_tribal"


def test_auction_packs_pod_with_separation_and_clearing_prices():
    result = run_auction(_ctx(pod_duration_sec=90))
    assert result.packed_pod
    assert result.filled_seconds <= 90
    assert result.competitive_separation
    cats = [ad.category for ad in result.packed_pod]
    assert len(cats) == len(set(cats))
    for ad in result.packed_pod:
        assert ad.duration_sec in {15, 30, 60}
        assert ad.clearing_cpm <= ad.bid_cpm + 1e-6
        assert ad.clearing_cpm >= 0
    assert any(b.status == "won" for b in result.bids)


def test_frequency_capping_filters_repeat_winners():
    state = SessionState()
    first = run_auction(_ctx(pod_duration_sec=60), state)
    winners = [ad.bidder_id for ad in first.packed_pod]
    assert winners
    # Exhaust the lowest cap by replaying auctions.
    for _ in range(8):
        run_auction(_ctx(pod_duration_sec=30, episode_phase="camp_life"), state)
    capped = run_auction(_ctx(pod_duration_sec=60, episode_phase="camp_life"), state)
    capped_ids = {b.bidder_id for b in capped.bids if b.freq_cap_status == "capped"}
    assert capped_ids


def test_phase_exclusions_filter_sportsbook_on_vote_reveal():
    result = run_auction(_ctx(episode_phase="vote_reveal", cliffhanger_type="next_episode"))
    tide = next(b for b in result.bids if b.bidder_id == "tidebet")
    assert tide.status == "filtered"
    assert "exclusion" in tide.reason.lower() or "blocked" in tide.reason.lower()


def test_sub_100ms_auction_latency_budget():
    totals = []
    for phase in ("camp_life", "immunity_challenge", "pre_tribal", "tribal_council"):
        for pod in (30, 45, 60, 90, 120):
            result = run_auction(_ctx(episode_phase=phase, pod_duration_sec=pod))
            lat = result.latency
            assert lat.retrieval_ms >= 0
            assert lat.scoring_ms >= 0
            assert lat.auction_ms >= 0
            assert lat.pod_packing_ms >= 0
            assert lat.total_ms < 100
            totals.append(lat.total_ms)
    p95 = sorted(totals)[int(0.95 * (len(totals) - 1))]
    assert p95 < 100
