from itertools import combinations

from app.catalog import list_bidders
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


def _brute(candidates: list[PackCandidate], pod: int) -> tuple[float, int]:
    best_by_bidder: dict[str, PackCandidate] = {}
    for cand in sorted(candidates, key=lambda c: (c.value, c.bid_cpm), reverse=True):
        if 0 < cand.duration_sec <= pod and cand.bidder_id not in best_by_bidder:
            best_by_bidder[cand.bidder_id] = cand
    pool = list(best_by_bidder.values())
    best_val = 0.0
    best_fill = 0
    for r in range(1, len(pool) + 1):
        for combo in combinations(pool, r):
            cats = [c.category for c in combo]
            if len(cats) != len(set(cats)):
                continue
            fill = sum(c.duration_sec for c in combo)
            if fill > pod:
                continue
            val = sum(c.value for c in combo)
            if val > best_val + 1e-9 or (abs(val - best_val) <= 1e-9 and fill > best_fill):
                best_val = val
                best_fill = fill
    return best_val, best_fill


def test_sparse_packer_matches_bruteforce_on_roster():
    candidates = []
    for bidder in list_bidders():
        for creative in bidder.creatives:
            candidates.append(
                PackCandidate(
                    bidder_id=bidder.bidder_id,
                    brand=bidder.brand,
                    category=bidder.category,
                    creative_id=creative.creative_id,
                    creative_name=creative.name,
                    duration_sec=creative.duration_sec,
                    bid_cpm=bidder.base_cpm,
                )
            )
    for pod in (30, 45, 60, 90, 120):
        packed = pack_pod(candidates, pod)
        assert competitive_separation_ok(packed)
        fill = sum(c.duration_sec for c in packed)
        value = sum(c.value for c in packed)
        best_val, best_fill = _brute(candidates, pod)
        assert abs(value - best_val) < 1e-6
        assert fill == best_fill
        assert fill <= pod


def test_packer_handles_non_grid_pod_duration():
    packed = pack_pod(
        [
            _c("a", "auto", 30, 20),
            _c("b", "snacks", 15, 10),
            _c("c", "travel", 15, 11),
        ],
        47,
    )
    assert sum(c.duration_sec for c in packed) <= 47
    assert competitive_separation_ok(packed)
