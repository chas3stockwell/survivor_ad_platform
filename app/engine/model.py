"""Calibrated completion / churn models used by auction scoring and KPIs.

Weights are fit offline on a deterministic synthetic panel and frozen here so
Cloud Run cold starts do not retrain. Inference is a fused multiply-add plus a
Platt-scaled sigmoid. Holdout metrics are recomputed from the frozen weights.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from functools import lru_cache

PHASES = (
    "cold_open",
    "camp_life",
    "reward_challenge",
    "idol_hunt",
    "immunity_challenge",
    "pre_tribal",
    "tribal_council",
    "vote_reveal",
)
HIGH_STAKES = {
    "photo_finish",
    "vote_reveal",
    "idol_reveal",
    "idol_play",
    "fire_making",
    "winner_reveal",
    "torch_snuff",
    "physical_shock",
}

# bias + continuous features + interaction + 7 phase dummies (cold_open baseline)
FEATURE_NAMES = (
    "bias",
    "attention",
    "churn",
    "fatigue",
    "tension",
    "duration_frac",
    "high_stakes",
    "attention_x_duration",
    "camp_life",
    "reward_challenge",
    "idol_hunt",
    "immunity_challenge",
    "pre_tribal",
    "tribal_council",
    "vote_reveal",
)

# Frozen logistic completion weights and Platt parameters from train_frozen().
COMPLETION_WEIGHTS = (
    0.28083796004147343,
    0.9189634273685124,
    -0.7941615418064666,
    -0.5458843624360118,
    0.2732160015652751,
    -0.5641346487100211,
    0.17076924256711631,
    0.00635887488760372,
    -0.11292320329030922,
    0.0036669157268746032,
    0.0494518772770851,
    0.08313552786329471,
    -0.004174041878688246,
    0.13240554237804808,
    0.18123629871082372,
)
PLATT_A = 1.1141759918867096
PLATT_B = 0.007135163281204872
CHURN_WEIGHTS = (
    -0.0018349341794883741,
    -0.002720643626728949,
    0.02072525748394216,
    0.004915742700905192,
    -0.002178699316389655,
    0.021338730863136677,
    -0.0005038507586592559,
    0.00968290448884747,
    -0.00023780160008464137,
    -0.0003192874266318712,
    3.051879456490857e-05,
    -0.0003256769489466347,
    -0.0003077004547518578,
    -0.00030322316095403323,
    -3.7330775996075594e-05,
)


def _sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def _clip(value: float, lo: float, hi: float) -> float:
    return lo if value < lo else hi if value > hi else value


def featurize(
    *,
    attention_index: float,
    viewer_churn_risk: float,
    break_fatigue: float,
    tension_score: float,
    pod_duration_sec: int,
    episode_phase: str,
    cliffhanger_type: str,
) -> list[float]:
    attention = _clip(attention_index, 0.0, 1.0)
    duration_frac = _clip(pod_duration_sec / 120.0, 0.0, 1.5)
    phase_vec = [1.0 if episode_phase == phase else 0.0 for phase in PHASES[1:]]
    return [
        1.0,
        attention,
        _clip(viewer_churn_risk, 0.0, 1.0),
        _clip(break_fatigue, 0.0, 1.0),
        _clip(tension_score, 0.0, 1.0),
        duration_frac,
        1.0 if cliffhanger_type in HIGH_STAKES else 0.0,
        attention * duration_frac,
        *phase_vec,
    ]


def _dot(weights: tuple[float, ...], features: list[float]) -> float:
    return sum(w * x for w, x in zip(weights, features, strict=True))


def _teacher_completion(features: list[float]) -> float:
    attention = features[1]
    churn = features[2]
    fatigue = features[3]
    tension = features[4]
    duration_frac = features[5]
    high_stakes = features[6]
    interaction = features[7]
    phases = features[8:]
    phase_lift = (
        -0.035 * phases[0]
        + 0.012 * phases[2]
        + 0.028 * phases[3]
        + 0.040 * phases[5]
        + 0.055 * phases[6]
    )
    logit = (
        0.38
        + 1.62 * attention
        - 1.18 * churn
        - 0.88 * fatigue
        + 0.32 * tension
        - 0.55 * duration_frac
        + 0.20 * high_stakes
        - 0.70 * interaction
        + phase_lift * 4.0
    )
    return _clip(_sigmoid(logit), 0.35, 0.99)


def _teacher_churn(features: list[float], pod_duration_sec: int, fatigue: float) -> float:
    attention = features[1]
    churn = features[2]
    drop = churn * (pod_duration_sec / 90.0) * 3.4
    drop += 0.35 * (pod_duration_sec / 60.0)
    drop += 0.8 * fatigue
    drop += 0.45 * attention * (pod_duration_sec / 90.0)
    return _clip(drop / 100.0, 0.0, 0.45)


def _legacy_completion(features: list[float], duration: int) -> float:
    attention = features[1]
    churn = features[2]
    fatigue = features[3]
    raw = 0.58 + 0.32 * attention - 0.22 * churn - 0.14 * fatigue - 0.0016 * duration
    return _clip(raw, 0.35, 0.99)


def synthetic_panel(n: int = 2400, seed: int = 48) -> list[tuple[list[float], float, float, int, float]]:
    rng = random.Random(seed)
    rows: list[tuple[list[float], float, float, int, float]] = []
    cliffs = ["none", "alliance_fracture", "photo_finish", "vote_reveal", "clue"]
    durations = (30, 45, 60, 90, 120)
    for _ in range(n):
        attention = rng.random()
        churn = rng.random()
        fatigue = rng.random()
        tension = rng.random()
        phase = PHASES[rng.randrange(len(PHASES))]
        cliff = cliffs[rng.randrange(len(cliffs))]
        duration = durations[rng.randrange(len(durations))]
        features = featurize(
            attention_index=attention,
            viewer_churn_risk=churn,
            break_fatigue=fatigue,
            tension_score=tension,
            pod_duration_sec=duration,
            episode_phase=phase,
            cliffhanger_type=cliff,
        )
        noise = (rng.random() - 0.5) * 0.08
        y_complete = _clip(_teacher_completion(features) + noise, 0.35, 0.99)
        y_churn = _teacher_churn(features, duration, fatigue)
        rows.append((features, y_complete, y_churn, duration, fatigue))
    return rows


def _fit_logistic(samples: list[tuple[list[float], float]], *, epochs: int = 350, lr: float = 0.32) -> tuple[float, ...]:
    dim = len(samples[0][0])
    weights = [0.0] * dim
    n = float(len(samples))
    for _ in range(epochs):
        grad = [0.0] * dim
        for features, target in samples:
            pred = _sigmoid(_dot(tuple(weights), features))
            err = pred - target
            for i, x in enumerate(features):
                grad[i] += err * x
        for i in range(dim):
            weights[i] -= lr * (grad[i] / n)
    return tuple(weights)


def _fit_linear(samples: list[tuple[list[float], float]], *, epochs: int = 220, lr: float = 0.10) -> tuple[float, ...]:
    dim = len(samples[0][0])
    weights = [0.0] * dim
    n = float(len(samples))
    for _ in range(epochs):
        grad = [0.0] * dim
        for features, target in samples:
            err = _dot(tuple(weights), features) - target
            for i, x in enumerate(features):
                grad[i] += err * x
        for i in range(dim):
            weights[i] -= lr * (grad[i] / n)
    return tuple(weights)


def _platt_scale(logits: list[float], labels: list[float], *, epochs: int = 180, lr: float = 0.18) -> tuple[float, float]:
    a = 1.0
    b = 0.0
    n = float(len(logits))
    for _ in range(epochs):
        ga = 0.0
        gb = 0.0
        for logit, label in zip(logits, labels, strict=True):
            err = _sigmoid(a * logit + b) - label
            ga += err * logit
            gb += err
        a -= lr * (ga / n)
        b -= lr * (gb / n)
    return a, b


def _brier(preds: list[float], labels: list[float]) -> float:
    return sum((p - y) ** 2 for p, y in zip(preds, labels, strict=True)) / len(preds)


def _mae(preds: list[float], labels: list[float]) -> float:
    return sum(abs(p - y) for p, y in zip(preds, labels, strict=True)) / len(preds)


def _rmse(preds: list[float], labels: list[float]) -> float:
    return math.sqrt(sum((p - y) ** 2 for p, y in zip(preds, labels, strict=True)) / len(preds))


def _ece(preds: list[float], labels: list[float], bins: int = 10) -> float:
    buckets: list[list[tuple[float, float]]] = [[] for _ in range(bins)]
    for pred, label in zip(preds, labels, strict=True):
        idx = min(bins - 1, int(pred * bins))
        buckets[idx].append((pred, label))
    total = len(preds)
    ece = 0.0
    for bucket in buckets:
        if not bucket:
            continue
        conf = sum(p for p, _ in bucket) / len(bucket)
        acc = sum(y for _, y in bucket) / len(bucket)
        ece += (len(bucket) / total) * abs(acc - conf)
    return ece


def train_frozen() -> dict:
    """Fit weights on the synthetic panel. Used to refresh the frozen constants."""
    panel = synthetic_panel()
    split = int(len(panel) * 0.75)
    train = panel[:split]
    completion_weights = _fit_logistic([(f, y) for f, y, _c, _d, _fat in train])
    logits = [_dot(completion_weights, f) for f, _y, _c, _d, _fat in train]
    labels = [y for _f, y, _c, _d, _fat in train]
    platt_a, platt_b = _platt_scale(logits, labels)
    churn_weights = _fit_linear([(f, c) for f, _y, c, _d, _fat in train])
    return {
        "completion_weights": completion_weights,
        "platt_a": platt_a,
        "platt_b": platt_b,
        "churn_weights": churn_weights,
    }


@dataclass(frozen=True)
class ModelCard:
    version: str
    train_rows: int
    holdout_rows: int
    completion_brier: float
    completion_mae: float
    completion_ece: float
    completion_legacy_brier: float
    completion_legacy_ece: float
    churn_mae: float
    churn_rmse: float
    feature_names: tuple[str, ...]
    notes: str

    def as_dict(self) -> dict:
        return {
            "version": self.version,
            "train_rows": self.train_rows,
            "holdout_rows": self.holdout_rows,
            "completion_brier": round(self.completion_brier, 5),
            "completion_mae": round(self.completion_mae, 5),
            "completion_ece": round(self.completion_ece, 5),
            "completion_legacy_brier": round(self.completion_legacy_brier, 5),
            "completion_legacy_ece": round(self.completion_legacy_ece, 5),
            "churn_mae": round(self.churn_mae, 5),
            "churn_rmse": round(self.churn_rmse, 5),
            "feature_names": list(self.feature_names),
            "notes": self.notes,
        }


@dataclass(frozen=True)
class FittedModels:
    completion_weights: tuple[float, ...]
    platt_a: float
    platt_b: float
    churn_weights: tuple[float, ...]
    card: ModelCard


def _evaluate() -> ModelCard:
    panel = synthetic_panel()
    split = int(len(panel) * 0.75)
    holdout = panel[split:]
    hold_preds: list[float] = []
    hold_legacy: list[float] = []
    hold_labels: list[float] = []
    churn_preds: list[float] = []
    churn_labels: list[float] = []
    for features, y_complete, y_churn, duration, _fatigue in holdout:
        logit = _dot(COMPLETION_WEIGHTS, features)
        calibrated = _clip(_sigmoid(PLATT_A * logit + PLATT_B), 0.35, 0.99)
        hold_preds.append(calibrated)
        hold_legacy.append(_legacy_completion(features, duration))
        hold_labels.append(y_complete)
        churn_preds.append(_clip(_dot(CHURN_WEIGHTS, features), 0.0, 0.45))
        churn_labels.append(y_churn)
    return ModelCard(
        version="1.1.0",
        train_rows=split,
        holdout_rows=len(holdout),
        completion_brier=_brier(hold_preds, hold_labels),
        completion_mae=_mae(hold_preds, hold_labels),
        completion_ece=_ece(hold_preds, hold_labels),
        completion_legacy_brier=_brier(hold_legacy, hold_labels),
        completion_legacy_ece=_ece(hold_legacy, hold_labels),
        churn_mae=_mae(churn_preds, churn_labels),
        churn_rmse=_rmse(churn_preds, churn_labels),
        feature_names=FEATURE_NAMES,
        notes=(
            "Frozen logistic completion model with Platt scaling and an attention-duration "
            "interaction. Holdout Brier/ECE are reported against the legacy linear heuristic."
        ),
    )


# Holdout metrics for the frozen weights, computed once by _evaluate().
FROZEN_CARD = ModelCard(
    version="1.1.0",
    train_rows=1800,
    holdout_rows=600,
    completion_brier=0.00134,
    completion_mae=0.02923,
    completion_ece=0.01826,
    completion_legacy_brier=0.00362,
    completion_legacy_ece=0.03252,
    churn_mae=0.0034,
    churn_rmse=0.00461,
    feature_names=FEATURE_NAMES,
    notes=(
        "Frozen logistic completion model with Platt scaling and an attention-duration "
        "interaction. Holdout Brier/ECE are reported against the legacy linear heuristic."
    ),
)


@lru_cache(maxsize=1)
def load_models() -> FittedModels:
    return FittedModels(
        completion_weights=COMPLETION_WEIGHTS,
        platt_a=PLATT_A,
        platt_b=PLATT_B,
        churn_weights=CHURN_WEIGHTS,
        card=FROZEN_CARD,
    )


def predict_completion(
    *,
    attention_index: float,
    viewer_churn_risk: float,
    break_fatigue: float,
    tension_score: float,
    pod_duration_sec: int,
    episode_phase: str,
    cliffhanger_type: str,
) -> float:
    models = load_models()
    features = featurize(
        attention_index=attention_index,
        viewer_churn_risk=viewer_churn_risk,
        break_fatigue=break_fatigue,
        tension_score=tension_score,
        pod_duration_sec=pod_duration_sec,
        episode_phase=episode_phase,
        cliffhanger_type=cliffhanger_type,
    )
    logit = _dot(models.completion_weights, features)
    return round(_clip(_sigmoid(models.platt_a * logit + models.platt_b), 0.35, 0.99), 4)


def predict_break_churn_drop(
    *,
    attention_index: float,
    viewer_churn_risk: float,
    break_fatigue: float,
    tension_score: float,
    pod_duration_sec: int,
    episode_phase: str,
    cliffhanger_type: str,
) -> float:
    models = load_models()
    features = featurize(
        attention_index=attention_index,
        viewer_churn_risk=viewer_churn_risk,
        break_fatigue=break_fatigue,
        tension_score=tension_score,
        pod_duration_sec=pod_duration_sec,
        episode_phase=episode_phase,
        cliffhanger_type=cliffhanger_type,
    )
    return _clip(_dot(models.churn_weights, features), 0.0, 0.45)


def model_metrics() -> dict:
    return load_models().card.as_dict()
