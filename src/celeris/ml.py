"""Global gradient-boosted model across all series (LightGBM).

Trained on stacked historical origins: for a forecast origin O, training rows come from earlier
origins o' < O whose target month is at or before O, so no row sees data after O.
Target = training demand / series scale, sample weight = scale, objective L1, so the loss is
absolute units (WAPE-aligned) while the model learns shapes shared across series.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import HORIZON, Data, per
from .features import FEATURES, Calendar, origin_frame
from .paths import CLEAN, OUT

CACHE = OUT / "cache"
FIRST_TRAIN_ORIGIN = "2020-06"
ORIGIN_STEP = 2
SEED = 7

PARAMS = dict(objective="l1", learning_rate=0.1, num_leaves=63, min_data_in_leaf=300,
              feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=1.0,
              seed=SEED, deterministic=True, force_row_wise=True, num_threads=4, verbose=-1)
ROUNDS = 300
# the four models of the final system: two point models (averaged) and two quantile models
MODEL_SPECS = {
    "lgb_l1": dict(objective="l1"),
    "lgb_tweedie": dict(objective="tweedie", tweedie_variance_power=1.2),
    "lgb_q10": dict(objective="quantile", alpha=0.10),
    "lgb_q90": dict(objective="quantile", alpha=0.90),
}


def build_frames(D: Data, last_origin: str, step: int = ORIGIN_STEP, first: str = FIRST_TRAIN_ORIGIN,
                 extra: list[str] = (), cache_name: str | None = None) -> pd.DataFrame:
    """Feature frames for training origins first..last_origin (every `step` months) plus `extra`."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{cache_name}.parquet" if cache_name else None
    if path is not None and path.exists():
        return pd.read_parquet(path)
    cal = Calendar(D)
    cols = sorted({D.col(first) + i for i in range(0, D.col(last_origin) - D.col(first) + 1, step)}
                  | {D.col(e) for e in extra})
    frames = []
    for o in cols:
        f = origin_frame(D, cal, o, HORIZON)
        f = f[f.c < D.T]
        num = f.select_dtypes("float64").columns
        f[num] = f[num].astype("float32")
        frames.append(f)
    out = pd.concat(frames, ignore_index=True)
    if path is not None:
        out.to_parquet(path, index=False)
    return out


def data_signature() -> str:
    import hashlib
    h = hashlib.md5((CLEAN / "demand_panel.parquet").read_bytes()).hexdigest()[:10]
    return h


def train(frames: pd.DataFrame, O: int, params=None, rounds=ROUNDS, features=FEATURES, target="yt",
          objective=None, alpha=None):
    import lightgbm as lgb
    tr = frames[(frames.origin_c < O) & (frames.c <= O) & frames.valid.astype(bool)]
    lab = tr[target].to_numpy()
    if target == "yt" and "kt" in tr:
        # a one-off cap is used as a label only if it was confirmed by the training origin O
        lab = np.where(tr["kt"].to_numpy() <= O, lab, tr["y"].to_numpy())
    y = lab / tr.scale.to_numpy()
    w = tr.scale.to_numpy()
    p = dict(PARAMS if params is None else params)
    if objective:
        p["objective"] = objective
    if alpha is not None:
        p["alpha"] = alpha
    ds = lgb.Dataset(tr[features], label=y, weight=w, categorical_feature=[f for f in features if
                                                                            str(tr[f].dtype) == "category"],
                     free_raw_data=False)
    return lgb.train(p, ds, num_boost_round=rounds)


def predict(model, frame: pd.DataFrame, features=FEATURES) -> np.ndarray:
    return np.clip(model.predict(frame[features]), 0, None) * frame.scale.to_numpy()


def train_all(frames: pd.DataFrame, O: int, specs=None) -> dict:
    out = {}
    for name, spec in (specs or MODEL_SPECS).items():
        p = dict(PARAMS)
        p.update(spec)
        out[name] = train(frames, O, params=p)
    return out


def predict_all(models: dict, frame: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({k: predict(m, frame) for k, m in models.items()}, index=frame.index)


def importance(model) -> pd.Series:
    imp = pd.Series(model.feature_importance("gain"), index=model.feature_name())
    return (imp / imp.sum()).sort_values(ascending=False)
