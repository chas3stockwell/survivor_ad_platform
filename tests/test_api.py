def test_health_and_docs(client):
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    docs = client.get("/docs")
    assert docs.status_code == 200
    home = client.get("/")
    assert home.status_code == 200
    assert "Survivor Ad Platform" in home.text
    favicon = client.get("/favicon.ico")
    assert favicon.status_code == 200


def test_list_and_get_episodes(client):
    listed = client.get("/api/v1/episodes")
    assert listed.status_code == 200
    episodes = listed.json()["episodes"]
    assert len(episodes) == 3
    detail = client.get("/api/v1/episodes/ep7-merge")
    assert detail.status_code == 200
    body = detail.json()
    assert body["beats"]
    assert body["protected_moments"]
    missing = client.get("/api/v1/episodes/does-not-exist")
    assert missing.status_code == 404


def test_simulate_compare_auction_and_bidders(client):
    sim = client.post(
        "/api/v1/simulate",
        json={"episode_id": "ep1-marooning", "policy": "balanced"},
    )
    assert sim.status_code == 200
    payload = sim.json()
    assert payload["breaks"]
    assert payload["kpis"]["p95_auction_latency_ms"] < 100
    assert payload["timeline"]

    compared = client.post("/api/v1/compare", json={"episode_id": "ep13-finale"})
    assert compared.status_code == 200
    policies = compared.json()["policies"]
    assert set(policies) == {"max_yield", "balanced", "viewer_first"}

    auction = client.post(
        "/api/v1/auction/bid",
        json={
            "episode_id": "ep1-marooning",
            "episode_phase": "immunity_challenge",
            "tension_score": 0.9,
            "pod_duration": 30,
            "attention_index": 0.95,
        },
    )
    assert auction.status_code == 200
    body = auction.json()
    assert body["bid_request"]["imp"][0]["video"]["poddur"] == 30
    assert body["latency"]["total_ms"] < 100
    assert body["packed_pod"]

    bidders = client.get("/api/v1/bidders")
    assert bidders.status_code == 200
    assert len(bidders.json()["bidders"]) >= 10


def test_custom_simulate_overrides(client):
    res = client.post(
        "/api/v1/simulate",
        json={
            "episode_id": "ep7-merge",
            "policy": "custom",
            "overrides": {
                "yield_weight": 1.4,
                "churn_penalty": 0.4,
                "max_pod_duration": 60,
                "min_spacing_sec": 240,
                "lockout_strictness": 1.0,
            },
        },
    )
    assert res.status_code == 200
    assert all(br["pod_duration_sec"] <= 60 for br in res.json()["breaks"])
