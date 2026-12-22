from app.catalog import EPISODES
from app.engine.simulate import compare_policies, simulate_episode


def test_policy_comparison_monotonicity():
    for episode_id in EPISODES:
        compared = compare_policies(episode_id)
        max_yield = compared.policies["max_yield"].kpis
        balanced = compared.policies["balanced"].kpis
        viewer = compared.policies["viewer_first"].kpis

        assert max_yield.total_ad_seconds >= balanced.total_ad_seconds >= viewer.total_ad_seconds
        assert max_yield.break_count >= viewer.break_count
        assert viewer.predicted_retention_pct >= balanced.predicted_retention_pct
        assert balanced.predicted_retention_pct >= max_yield.predicted_retention_pct
        assert viewer.predicted_churn_pct <= max_yield.predicted_churn_pct
        assert max_yield.total_revenue_usd >= viewer.total_revenue_usd


def test_simulation_kpis_and_latency_budget():
    result = simulate_episode("ep1-marooning", "balanced")
    assert result.kpis.break_count >= 1
    assert result.kpis.p95_auction_latency_ms < 100
    assert 0 < result.kpis.pod_fill_rate <= 1
    assert result.kpis.predicted_retention_pct > 80
    for br in result.breaks:
        assert br.pod_duration_sec in {30, 45, 60, 90, 120}
        assert br.auction.latency.total_ms < 100
        video = br.auction.bid_request["imp"][0]["video"]
        assert video["poddur"] == br.pod_duration_sec
        assert br.auction.bid_request["ext"]["survivor"]["episode_phase"] == br.phase
