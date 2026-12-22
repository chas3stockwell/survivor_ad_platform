"""Duration-aware pod packing with competitive separation."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PackCandidate:
    bidder_id: str
    brand: str
    category: str
    creative_id: str
    creative_name: str
    duration_sec: int
    bid_cpm: float

    @property
    def value(self) -> float:
        """Yield proxy: CPM scaled by duration (spend for a filled slot)."""
        return self.bid_cpm * (self.duration_sec / 30.0)


def pack_pod(
    candidates: list[PackCandidate],
    pod_duration_sec: int,
) -> list[PackCandidate]:
    """Exact DP knapsack: max yield, duration <= pod, unique bidder and category."""
    if pod_duration_sec <= 0 or not candidates:
        return []

    best_by_bidder: dict[str, PackCandidate] = {}
    for cand in sorted(candidates, key=lambda c: (c.value, c.bid_cpm), reverse=True):
        if cand.duration_sec > pod_duration_sec or cand.duration_sec <= 0:
            continue
        if cand.bidder_id not in best_by_bidder:
            best_by_bidder[cand.bidder_id] = cand
    pool = list(best_by_bidder.values())
    if not pool:
        return []

    categories = sorted({c.category for c in pool})
    cat_index = {name: i for i, name in enumerate(categories)}
    mask_count = 1 << len(categories)

    # dp[t][mask] = (value, chosen pool indices)
    dp: list[list[tuple[float, tuple[int, ...]]]] = [
        [(-1.0, ()) for _ in range(mask_count)] for _ in range(pod_duration_sec + 1)
    ]
    dp[0][0] = (0.0, ())

    for idx, cand in enumerate(pool):
        bit = 1 << cat_index[cand.category]
        for t in range(pod_duration_sec, cand.duration_sec - 1, -1):
            prev_t = t - cand.duration_sec
            for mask in range(mask_count):
                if mask & bit:
                    continue
                prev_val, prev_choice = dp[prev_t][mask]
                if prev_val < 0:
                    continue
                new_mask = mask | bit
                new_val = prev_val + cand.value
                current_val, _ = dp[t][new_mask]
                if new_val > current_val + 1e-9:
                    dp[t][new_mask] = (new_val, prev_choice + (idx,))

    best_val = -1.0
    best_choice: tuple[int, ...] = ()
    best_fill = -1
    for t in range(pod_duration_sec + 1):
        for mask in range(mask_count):
            val, choice = dp[t][mask]
            if val < 0:
                continue
            better_value = val > best_val + 1e-9
            better_fill = abs(val - best_val) <= 1e-9 and t > best_fill
            if better_value or better_fill:
                best_val = val
                best_choice = choice
                best_fill = t

    packed = [pool[i] for i in best_choice]
    packed.sort(key=lambda c: (-c.duration_sec, -c.bid_cpm, c.brand))
    return packed


def competitive_separation_ok(packed: list[PackCandidate]) -> bool:
    categories = [c.category for c in packed]
    bidders = [c.bidder_id for c in packed]
    return len(categories) == len(set(categories)) and len(bidders) == len(set(bidders))
