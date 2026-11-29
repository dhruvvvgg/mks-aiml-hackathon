"""Origin-available macro rerun: no macro value from a month after the origin enters any origin's feature."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("oa", ROOT / "experiments" / "macro_level" / "origin_available.py")
OA = importlib.util.module_from_spec(spec)
spec.loader.exec_module(OA)


def test_no_macro_month_after_origin_enters_the_feature():
    pred = pd.read_parquet(ROOT / "outputs" / "backtest_predictions.parquet", columns=["origin", "Date"])
    mac = OA.ML._macro()
    for o, dates in pred.groupby("origin").Date.unique().items():
        cut = OA.ML.mi(o)
        poisoned = {m: (v if m <= cut else np.nan) for m, v in mac.items()}   # any later month would give NaN
        for t in dates:
            a, b = OA.months_used(t, o)
            assert a <= cut and b <= cut
            x = OA.feature_available(t, o, poisoned)
            assert np.isfinite(x) and x == OA.feature_available(t, o, mac)
        held = [t for t in dates if OA.ML.mi(t) - OA.ML.LAG > cut]
        assert held and all(OA.feature_available(t, o, mac) == OA.feature_available(held[0], o, mac) for t in held)
