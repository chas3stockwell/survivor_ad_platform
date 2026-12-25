from app.engine.auction import AuctionContext, predicted_completion_rate
from app.engine.model import model_metrics, predict_completion
from app.engine.simulate import compare_policies


def test_model_holdout_beats_legacy_heuristic():
    from app.engine.model import _evaluate

    live = _evaluate()
    metrics = model_metrics()
    assert metrics["holdout_rows"] >= 400
    assert live.completion_brier < live.completion_legacy_brier
    assert live.completion_ece < live.completion_legacy_ece
    assert live.completion_ece < 0.08
    assert live.churn_mae < 0.03
    assert abs(metrics["completion_brier"] - round(live.completion_brier, 5)) < 1e-9


def test_completion_predictions_are_bounded_and_monotone_in_attention():
    low = predict_completion(
        attention_index=0.2,
        viewer_churn_risk=0.3,
        break_fatigue=0.2,
        tension_score=0.4,
        pod_duration_sec=60,
        episode_phase="camp_life",
        cliffhanger_type="none",
    )
    high = predict_completion(
        attention_index=0.95,
        viewer_churn_risk=0.3,
        break_fatigue=0.2,
        tension_score=0.4,
        pod_duration_sec=60,
        episode_phase="camp_life",
        cliffhanger_type="none",
    )
    assert 0.35 <= low <= 0.99
    assert 0.35 <= high <= 0.99
    assert high > low


def test_auction_uses_calibrated_completion_rate():
    ctx = AuctionContext(
        episode_id="ep1-marooning",
        episode_phase="pre_tribal",
        tension_score=0.82,
        viewer_churn_risk=0.28,
        attention_index=0.86,
        break_fatigue=0.12,
        pod_duration_sec=60,
        cliffhanger_type="alliance_fracture",
        scene_context_tags=["strategy"],
    )
    rate = predicted_completion_rate(ctx)
    assert 0.35 <= rate <= 0.99


def test_policy_retention_order_holds_with_calibrated_churn():
    compared = compare_policies("ep1-marooning")
    viewer = compared.policies["viewer_first"].kpis.predicted_retention_pct
    balanced = compared.policies["balanced"].kpis.predicted_retention_pct
    max_yield = compared.policies["max_yield"].kpis.predicted_retention_pct
    assert viewer >= balanced >= max_yield
