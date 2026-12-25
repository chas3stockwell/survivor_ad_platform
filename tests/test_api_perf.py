def test_health_ready_and_model(client):
    health = client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["service"] == "survivor-ad-platform"
    assert "version" in body
    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    model = client.get("/api/v1/model")
    assert model.status_code == 200
    payload = model.json()
    assert payload["completion_brier"] < payload["completion_legacy_brier"]


def test_gzip_and_timing_headers(client):
    res = client.get("/api/v1/bidders", headers={"Accept-Encoding": "gzip"})
    assert res.status_code == 200
    assert res.headers.get("X-Response-Time-Ms")
    assert "max-age" in res.headers.get("Cache-Control", "")
    # Starlette test client may decode gzip automatically; payload must still parse.
    assert len(res.json()["bidders"]) >= 10


def test_cached_episode_detail_matches_catalog(client):
    listed = client.get("/api/v1/episodes").json()["episodes"]
    detail = client.get(f"/api/v1/episodes/{listed[0]['episode_id']}")
    assert detail.status_code == 200
    assert detail.json()["beats"]
    missing = client.get("/api/v1/episodes/missing")
    assert missing.status_code == 404
