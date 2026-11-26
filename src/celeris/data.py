"""Series x month matrices used by every model and the backtest."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .paths import CLEAN

HORIZON = 19


def per(s) -> int:
    return pd.Period(s, "M").ordinal


def per_str(o: int) -> str:
    return str(pd.Period(ordinal=int(o), freq="M"))


@dataclass
class Data:
    keys: pd.DataFrame          # one row per series: SKU_ID, Region + attributes
    t0: int                     # ordinal of column 0
    Y: np.ndarray               # unconstrained demand, NaN where missing or outside active window
    Yt: np.ndarray              # training target (one-off orders capped), NaN where missing
    Yf: np.ndarray              # demand with holes imputed (features only); NaN outside window
    U: np.ndarray               # shipped units as recorded (constrained), NaN where missing
    active: np.ndarray          # bool: a panel row exists (inside the series' observed window)
    clean: np.ndarray | None = None  # bool: target read straight from the raw file, no reconstruction
    KT: np.ndarray | None = None     # column index from which a one-off cap is known (inf: never)

    @property
    def T(self) -> int:
        return self.Y.shape[1]

    def col(self, period: str) -> int:
        return per(period) - self.t0

    def months(self) -> list[str]:
        return [per_str(self.t0 + i) for i in range(self.T)]


def load(path=None) -> Data:
    p = pd.read_parquet(path or CLEAN / "demand_panel.parquet")
    master = pd.read_parquet(CLEAN / "sku_master_clean.parquet").set_index("SKU_ID")
    p["o"] = pd.PeriodIndex(p.Date, freq="M").astype("int64")
    t0, t1 = int(p.o.min()), int(p.o.max())
    keys = (p.sort_values("o").groupby(["SKU_ID", "Region"])
            .agg(Family_Code=("Family_Code", "last"), Product_Family=("Product_Family", "last"),
                 Sales_Channel=("Sales_Channel", "last"), Customer_Name=("Customer_Name", "last"),
                 Powertrain_Application=("Powertrain_Application", "last"),
                 first=("o", "min"), last=("o", "max")).reset_index())
    keys["Launch_Date"] = keys.SKU_ID.map(master["Launch_Date"])
    keys["EOL_Date"] = keys.SKU_ID.map(master["EOL_Date"])
    keys["sid"] = np.arange(len(keys))
    sid = p.merge(keys[["SKU_ID", "Region", "sid"]], on=["SKU_ID", "Region"]).sid.to_numpy()
    p = p.assign(sid=sid)
    n, T = len(keys), t1 - t0 + 1

    def mat(col):
        m = np.full((n, T), np.nan)
        m[p.sid.to_numpy(), (p.o - t0).to_numpy()] = p[col].to_numpy(float)
        return m

    act = np.zeros((n, T), bool)
    act[p.sid.to_numpy(), (p.o - t0).to_numpy()] = True
    cl = np.zeros((n, T), bool)
    ok = (p.demand_flag == "observed") & (p.units_flag.fillna("") == "")
    cl[p.sid.to_numpy()[ok], (p.o - t0).to_numpy()[ok]] = True
    kt = mat("spike_known_t") - t0 if "spike_known_t" in p else np.full((n, T), np.nan)
    kt = np.where(np.isnan(kt), np.inf, kt)
    return Data(keys=keys, t0=t0, Y=mat("demand"), Yt=mat("demand_train"), Yf=mat("demand_filled"),
                U=mat("Units_Sold"), active=act, clean=cl, KT=kt)
