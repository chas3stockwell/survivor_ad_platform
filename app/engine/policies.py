"""Tunable ad-decisioning policies and custom PM overrides."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace

from app.models import PolicyOverrides

POD_DURATIONS = (30, 45, 60, 90, 120)


@dataclass(frozen=True)
class PolicyParams:
    name: str
    yield_weight: float
    churn_penalty: float
    max_pod_duration: int
    min_spacing_sec: int
    lockout_strictness: float
    trigger_threshold: float
    duration_bias: float
    fatigue_threshold: float

    def as_dict(self) -> dict[str, float]:
        data = asdict(self)
        data.pop("name")
        return {k: float(v) for k, v in data.items()}


PRESETS: dict[str, PolicyParams] = {
    "max_yield": PolicyParams(
        name="max_yield",
        yield_weight=1.55,
        churn_penalty=0.28,
        max_pod_duration=120,
        min_spacing_sec=180,
        lockout_strictness=0.65,
        trigger_threshold=0.12,
        duration_bias=1.0,
        fatigue_threshold=0.92,
    ),
    "balanced": PolicyParams(
        name="balanced",
        yield_weight=1.0,
        churn_penalty=0.95,
        max_pod_duration=90,
        min_spacing_sec=300,
        lockout_strictness=0.88,
        trigger_threshold=0.38,
        duration_bias=0.0,
        fatigue_threshold=0.78,
    ),
    "viewer_first": PolicyParams(
        name="viewer_first",
        yield_weight=0.48,
        churn_penalty=1.85,
        max_pod_duration=60,
        min_spacing_sec=480,
        lockout_strictness=1.0,
        trigger_threshold=0.62,
        duration_bias=-1.0,
        fatigue_threshold=0.58,
    ),
}


def resolve_policy(name: str, overrides: PolicyOverrides | None = None) -> PolicyParams:
    """Return a named preset, optionally with PM overrides applied."""
    if name == "custom":
        base = PRESETS["balanced"]
        params = replace(base, name="custom")
    elif name in PRESETS:
        params = PRESETS[name]
    else:
        raise ValueError(f"Unknown policy: {name}")

    if overrides is None:
        return params

    updates: dict[str, float | int] = {}
    if overrides.yield_weight is not None:
        updates["yield_weight"] = overrides.yield_weight
    if overrides.churn_penalty is not None:
        updates["churn_penalty"] = overrides.churn_penalty
    if overrides.max_pod_duration is not None:
        allowed = [d for d in POD_DURATIONS if d <= overrides.max_pod_duration]
        updates["max_pod_duration"] = max(allowed) if allowed else 30
    if overrides.min_spacing_sec is not None:
        updates["min_spacing_sec"] = overrides.min_spacing_sec
    if overrides.lockout_strictness is not None:
        updates["lockout_strictness"] = overrides.lockout_strictness
    if overrides.trigger_threshold is not None:
        updates["trigger_threshold"] = overrides.trigger_threshold
    if overrides.duration_bias is not None:
        updates["duration_bias"] = overrides.duration_bias
    if updates:
        params = replace(params, **updates)
        if name != "custom" and overrides is not None:
            params = replace(params, name=name)
    return params


def lockout_buffer_sec(strictness: float) -> int:
    """Seconds of padding around a protected moment. Always at least the beat itself."""
    return int(round(8 + 40 * max(0.0, min(1.0, strictness))))
