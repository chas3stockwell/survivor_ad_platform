from app.engine.packing import PackCandidate, competitive_separation_ok, pack_pod


def _c(bidder, category, duration, bid, creative=None):
    return PackCandidate(
        bidder_id=bidder,
        brand=bidder,
        category=category,
        creative_id=creative or f"{bidder}-{duration}",
        creative_name=f"{bidder} {duration}",
        duration_sec=duration,
        bid_cpm=bid,
    )


def test_knapsack_fills_sixty_second_pod():
    packed = pack_pod(
        [
            _c("apex", "auto", 30, 24),
            _c("crunch", "snacks", 15, 12),
            _c("trail", "outdoor", 15, 14),
            _c("wander", "travel", 60, 18),
        ],
        60,
    )
    assert sum(c.duration_sec for c in packed) == 60
    assert competitive_separation_ok(packed)


def test_competitive_separation_blocks_same_category():
    packed = pack_pod(
        [
            _c("trailforge", "outdoor", 30, 22),
            _c("summitpack", "outdoor", 30, 21),
            _c("crunchisle", "snacks", 15, 11),
            _c("apex", "auto", 15, 20),
        ],
        60,
    )
    categories = [c.category for c in packed]
    assert categories.count("outdoor") <= 1
    assert competitive_separation_ok(packed)
    assert sum(c.duration_sec for c in packed) <= 60


def test_packer_never_exceeds_pod_duration():
    packed = pack_pod(
        [
            _c("a", "auto", 60, 20),
            _c("b", "travel", 60, 19),
            _c("c", "snacks", 15, 10),
        ],
        45,
    )
    assert sum(c.duration_sec for c in packed) <= 45
    assert all(c.duration_sec in {15, 30, 60} for c in packed)


def test_one_creative_per_bidder():
    packed = pack_pod(
        [
            _c("apex", "auto", 30, 24, "ax-30"),
            _c("apex", "auto", 60, 26, "ax-60"),
            _c("snacks", "snacks", 15, 10),
        ],
        90,
    )
    bidders = [c.bidder_id for c in packed]
    assert len(bidders) == len(set(bidders))
