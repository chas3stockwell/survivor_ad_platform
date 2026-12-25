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


def _best_per_bidder(
    candidates: list[PackCandidate], pod_duration_sec: int
) -> list[PackCandidate]:
    best_by_bidder: dict[str, PackCandidate] = {}
    for cand in sorted(candidates, key=lambda c: (c.value, c.bid_cpm), reverse=True):
        if cand.duration_sec > pod_duration_sec or cand.duration_sec <= 0:
            continue
        if cand.bidder_id not in best_by_bidder:
            best_by_bidder[cand.bidder_id] = cand
    return list(best_by_bidder.values())


def _pack_sparse(pool: list[PackCandidate], pod_duration_sec: int) -> list[PackCandidate]:
    """Sparse 0/1 knapsack over reachable (filled_seconds, category_mask) states.

    The previous dense table allocated ``(pod_duration+1) * 2^categories`` cells and
    spent most of a simulation inside Python nested loops. Reachable states are a
    small subset of that table, so we only expand legal additions.
    """
    categories = sorted({c.category for c in pool})
    cat_index = {name: i for i, name in enumerate(categories)}
    values = [c.value for c in pool]
    durations = [c.duration_sec for c in pool]
    bits = [1 << cat_index[c.category] for c in pool]

    # state key -> (value, choice tuple)
    states: dict[tuple[int, int], tuple[float, tuple[int, ...]]] = {(0, 0): (0.0, ())}

    for idx in range(len(pool)):
        duration = durations[idx]
        bit = bits[idx]
        value = values[idx]
        snapshot = list(states.items())
        for (filled, mask), (prev_val, prev_choice) in snapshot:
            if mask & bit:
                continue
            new_filled = filled + duration
            if new_filled > pod_duration_sec:
                continue
            new_mask = mask | bit
            new_val = prev_val + value
            key = (new_filled, new_mask)
            current = states.get(key)
            if current is None or new_val > current[0] + 1e-9:
                states[key] = (new_val, prev_choice + (idx,))

    best_val = -1.0
    best_choice: tuple[int, ...] = ()
    best_fill = -1
    for (filled, _mask), (val, choice) in states.items():
        better_value = val > best_val + 1e-9
        better_fill = abs(val - best_val) <= 1e-9 and filled > best_fill
        if better_value or better_fill:
            best_val = val
            best_choice = choice
            best_fill = filled

    packed = [pool[i] for i in best_choice]
    packed.sort(key=lambda c: (-c.duration_sec, -c.bid_cpm, c.brand))
    return packed


def pack_pod(
    candidates: list[PackCandidate],
    pod_duration_sec: int,
) -> list[PackCandidate]:
    """Exact knapsack: max yield, duration <= pod, unique bidder and category."""
    if pod_duration_sec <= 0 or not candidates:
        return []

    pool = _best_per_bidder(candidates, pod_duration_sec)
    if not pool:
        return []
    return _pack_sparse(pool, pod_duration_sec)


def competitive_separation_ok(packed: list[PackCandidate]) -> bool:
    categories = [c.category for c in packed]
    bidders = [c.bidder_id for c in packed]
    return len(categories) == len(set(categories)) and len(bidders) == len(set(bidders))
