"""Final 19-month forecast (2026-11 to 2028-05) and submission.csv.

Outputs
- outputs/forecast_full.parquet     : one row per test row with P10/P50/P90, point, flags, revenue
- outputs/forecast_hierarchy.parquet: coherent aggregates with aggregate P10/P90
- outputs/forecast_checks.json      : coherence and sanity checks
- submission.csv                    : Date, SKU_ID, Region, Units_Sold_Forecast
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import hybrid, lifecycle, ml
from .backtest import AGG_LEVELS, h_bucket
from .data import HORIZON, load, per, per_str
from .features import Calendar, origin_frame
from .paths import CLEAN, OUT, ROOT

FIRST = "2026-11"
LAST = "2028-05"
SHUTDOWN_EVENT = "EV-062"     # Orion Driveline North America planned retooling shutdown
SHUTDOWN_ANALOGUE = "EV-038"  # Nexon Motor Group Europe strike: measured effect used for EV-062


def _dormant_levels(D) -> dict:
    """sid -> mean monthly demand over the 12 observed months up to the last order."""
    out = {}
    for i in range(D.Y.shape[0]):
        row = D.Y[i]
        ok = ~np.isnan(row)
        if not ok.any():
            continue
        pos = np.flatnonzero(ok & (np.nan_to_num(row) > 0))
        if not len(pos):
            continue
        vals = row[: pos[-1] + 1]
        vals = vals[~np.isnan(vals)][-12:]
        out[i] = float(vals.mean())
    return out


def price_table(master: pd.DataFrame, months: list[str]) -> pd.DataFrame:
    """Price assumption: 2026 list price, +4.5% from 2027-01 (EV-059), a further +4.0% from 2028-01
    (EV-065). New SKUs without a price take their predecessor's price."""
    ref = pd.read_parquet(CLEAN / "price_reference.parquet")
    ev = pd.read_parquet(CLEAN / "events_clean.parquet")
    inc = ev[(ev.Event_Type == "Price Change") & (ev.Start_Month >= FIRST)].set_index("Start_Month").Pct
    base = ref[ref.price_period == "2026"].set_index("SKU_ID").ref_price
    succ = master[master.Replaces_SKU.notna()].set_index("SKU_ID").Replaces_SKU
    for s, pred in succ.items():
        if s not in base.index and pred in base.index:
            base[s] = base[pred]
    rows = []
    for m in months:
        f = np.prod([1 + v / 100 for k, v in inc.items() if k <= m])
        rows.append(pd.DataFrame({"SKU_ID": base.index, "Date": m, "price_assumed": (base * f).round(2).to_numpy()}))
    return pd.concat(rows, ignore_index=True), {k: float(v) for k, v in inc.items()}


def run() -> dict:
    D = load()
    cal = Calendar(D)
    master = pd.read_parquet(CLEAN / "sku_master_clean.parquet")
    test = pd.read_parquet(CLEAN / "test_clean.parquet")
    events = pd.read_parquet(OUT / "event_effects.parquet")
    calib = json.load(open(OUT / "interval_calibration.json"))
    months = [per_str(o) for o in range(per(FIRST), per(LAST) + 1)]
    assert len(months) == HORIZON

    O = D.T - 1                                   # origin = 2026-10
    keymap = D.keys.set_index(["SKU_ID", "Region"]).sid
    tk = test[["SKU_ID", "Region"]].drop_duplicates()
    tk["sid"] = [keymap.get((a, b), -1) for a, b in zip(tk.SKU_ID, tk.Region)]
    hist = tk[tk.sid >= 0]
    new = tk[tk.sid < 0]

    frames = ml.build_frames(D, "2026-09", extra=["2023-04", "2023-10", "2024-04", "2024-10", "2025-03", per_str(D.t0 + O)],
                             cache_name=f"frames_s{ml.ORIGIN_STEP}_{ml.data_signature()}")
    models = ml.train_all(frames, O)
    fr = origin_frame(D, cal, O, HORIZON, with_target=False, sids=hist.sid.to_numpy())
    preds = ml.predict_all(models, fr)
    # same rows without the planned customer shutdown, so the measured analogue effect is applied
    # explicitly (one historical example is too few for the model to learn it reliably)
    fr0 = fr.copy()
    fr0["cust_shutdown"] = 0.0
    preds0 = ml.predict_all(models, fr0)
    comb = hybrid.combine(fr, preds0, calib)
    from . import generative
    dorm = fr.dormant.to_numpy() > 0
    gen = generative.generate(D, O, HORIZON, sids=hist.sid.to_numpy())
    comb = hybrid.ensemble_with_generative(comb, gen, dorm)
    p_order = comb[["sid", "h"]].merge(gen[["sid", "h", "p_order"]], on=["sid", "h"], how="left").p_order.fillna(0.0)
    ev_growth = hybrid.ev_same_store_growth(D, O)
    ev_fires, ev_growth_windows = hybrid.ev_switch_fires(D, O)
    p50_pre_switch = comb.p50.to_numpy()
    mix, _ = hybrid.ev_plateau_rescale(comb, D.keys, ev_growth, dorm, ev_only=False, fires=True)   # rejected design (D57)
    on, _ = hybrid.ev_plateau_rescale(comb, D.keys, ev_growth, dorm, fires=True)   # EV hold, kept as a scenario (D64)
    comb, ev_switch = hybrid.ev_plateau_rescale(comb, D.keys, ev_growth, dorm, fires=ev_fires)

    def _ratio(x):
        c = comb.p50.to_numpy()
        return np.where(c > 0, np.asarray(x) / np.where(c > 0, c, 1.0), 1.0)
    # every later step scales or zeroes P50, so these ratios carry the alternative versions through
    ev_mix_ratio, ev_off_ratio, ev_on_ratio = _ratio(mix.p50), _ratio(p50_pre_switch), _ratio(on.p50)
    # macro level adjustment (D87, D88): per-family, per-month multiplier on P50 and the uncalibrated
    # quantiles, coefficients fitted on all five backtest origins' (pre-adjustment) errors; applied to history
    # series (new launches follow the launch curve, as in the backtest, which scores only series with history)
    from . import macro_level
    bt = pd.read_parquet(OUT / "backtest_predictions.parquet")
    mm, macro_fit = macro_level.forecast_multipliers(bt, months, "hybrid_pre_macro")
    mm.to_parquet(OUT / "macro_level_multipliers.parquet", index=False)
    macro_level.write_coefficients(None, macro_fit)
    mkey = mm.set_index(["Family_Code", "Date"]).multiplier
    fam_row = D.keys.Family_Code.to_numpy()[fr.sid.to_numpy()]
    date_row = [per_str(D.t0 + c) for c in fr.c]
    macro_mult = mkey.reindex(list(zip(fam_row, date_row))).to_numpy()
    if np.isnan(macro_mult).any():
        raise ValueError("macro multiplier missing for some forecast rows")
    for c in ["p50", "q10", "q90"]:
        comb[c] = comb[c].to_numpy() * macro_mult
    comb["p10"], comb["p90"] = hybrid.apply_calibration_groups(comb.p50, comb.q10, comb.q90, fr.cyc_k.to_numpy(), calib)
    comb["p10"], comb["p90"] = hybrid.apply_top_decile(comb.p50, comb.p10, comb.p90, calib.get("top_decile"))
    comb.loc[dorm, ["p10", "p90"]] = 0.0
    k = D.keys
    out = pd.DataFrame({"sid": fr.sid.to_numpy(), "h": fr.h.to_numpy(),
                        "Date": [per_str(D.t0 + c) for c in fr.c], "p50": comb.p50.to_numpy(),
                        "p10": comb.p10.to_numpy(), "p90": comb.p90.to_numpy(),
                        "cycle": comb.cycle.to_numpy(), "lgb_l1": comb.lgb_l1.to_numpy(),
                        "lgb_tweedie": comb.lgb_tweedie.to_numpy(), "anchor": comb.anchor.to_numpy(),
                        "dormant": fr.dormant.to_numpy().astype(bool), "cyc_k": fr.cyc_k.to_numpy(),
                        "cust_shutdown": fr.cust_shutdown.to_numpy(),
                        "hybrid_lgb": comb.hybrid_lgb.to_numpy(), "generative": comb.generative.to_numpy(),
                        "macro_multiplier": macro_mult, "ev_off_ratio": ev_off_ratio, "ev_on_ratio": ev_on_ratio, "ev_mix_ratio": ev_mix_ratio, "p_order": np.where(dorm, 0.0, p_order.to_numpy())})
    out["model"] = "ensemble: 0.5 lightgbm hybrid + 0.5 generative, family cycle level" + (
        ", EV plateau rescale" if ev_switch else "")
    out["SKU_ID"] = k.SKU_ID.to_numpy()[out.sid]
    out["Region"] = k.Region.to_numpy()[out.sid]
    out["lgb_with_shutdown_flag"] = ((preds.lgb_l1 + preds.lgb_tweedie) / 2 * comb.anchor).to_numpy()

    # planned customer shutdown (EV-062) with the measured effect of the analogue event
    # The only analogue is a strike (EV-038: 0.22 of normal, ~15% caught up later); a planned
    # retooling has no direct precedent and Orion's normal July already sits at the NA-wide July
    # dip. P50 takes the geometric midpoint between no effect and the analogue (sqrt(0.22) ~ 0.47),
    # P10 the full analogue effect, P90 no effect: a deliberately modest centre with a wide band.
    eff = float(events.set_index("Event_ID").at[SHUTDOWN_ANALOGUE, "effect_ratio"])
    mid = float(np.sqrt(eff))
    sd = out.cust_shutdown > 0
    out.loc[sd, "p50"] = out.loc[sd, "p50"] * mid
    out.loc[sd, "p10"] = out.loc[sd, "p10"] * eff
    out["event_adjusted"] = np.where(
        sd, f"{SHUTDOWN_EVENT} P50 x{mid:.2f}, P10 x{eff:.2f}, P90 unadjusted ({SHUTDOWN_ANALOGUE} analogue)", "")

    # lost accounts: P50 0 (none of 16 resumed in 155 origin-series cases), P90 = the series'
    # monthly level in the 12 months before it stopped: an explicit 'account returns' scenario
    dormant_lvl = _dormant_levels(D)
    dm = out.dormant.to_numpy()
    out.loc[dm, "p90"] = [dormant_lvl.get(s_, 0.0) for s_ in out.loc[dm, "sid"]]

    # new launches without history
    lp = lifecycle.learn()
    cs = calib.get("cold_start", {})
    if "ratio_q10" in cs:
        lp["launch_ratio_q10"], lp["launch_ratio_q90"] = cs["ratio_q10"], cs["ratio_q90"]
    rp = calib.get("replacement", {})
    if "replacement_ratio_q10" in rp:
        lp["replacement_ratio_q10"], lp["replacement_ratio_q90"] = rp["replacement_ratio_q10"], rp["replacement_ratio_q90"]
    lifecycle.save(lp)
    nk = new.merge(master[["SKU_ID", "Family_Code", "Launch_Date"]], on="SKU_ID")
    lf = lifecycle.launch_forecast(nk, months, lp)
    lf["model"] = "launch curve x family-region launch level"
    lf["new_launch"] = True
    out["new_launch"] = False
    out = pd.concat([out, lf], ignore_index=True)

    # lifecycle rules (rule 5, EOL run-down)
    out = hybrid.apply_lifecycle(out, master, lp, successors_with_rows=test.SKU_ID.unique())

    # attach test attributes and check keys
    t = test[["Date", "SKU_ID", "Region", "Product_Family", "Business_Unit", "SKU_Description",
              "Customer_Name", "Sales_Channel"]]
    full = t.merge(out, on=["Date", "SKU_ID", "Region"], how="left", validate="one_to_one")
    if full.p50.isna().any():
        raise ValueError(f"{int(full.p50.isna().sum())} test rows without a forecast")
    full["Family_Code"] = full.SKU_ID.str[:3]
    full["Powertrain_Application"] = full.SKU_ID.map(master.set_index("SKU_ID").Powertrain_Application)
    for c in ["p10", "p50", "p90"]:
        full[c] = full[c].clip(lower=0)
    full["p10"] = np.minimum(full.p10, full.p50)
    full["p90"] = np.maximum(full.p90, full.p50)
    full["point_forecast"] = np.floor(full.p50 + 0.5).astype(int)
    # the forecast without the macro level adjustment, kept as a scenario (D89): every later rule scales or zeroes P50
    # after the multiplier, so dividing it back out gives the non-macro P50 row by row
    # (rows added after the multiplier, such as launches on the launch curve, carry no multiplier: 1)
    full["macro_multiplier"] = full.macro_multiplier.fillna(1.0)
    full["p50_base_no_macro"] = full.p50 / full.macro_multiplier
    full["p50_ev_switch_off"] = full.p50 * full.ev_off_ratio.fillna(1.0)
    full["p50_ev_switch_mix_shift"] = full.p50 * full.ev_mix_ratio.fillna(1.0)
    full["p50_ev_switch_on"] = full.p50 * full.ev_on_ratio.fillna(1.0)
    # order timing from the generative model (best order-timing score, D55); launches have no fitted
    # cycle and follow the launch curve's monthly orders
    lc_zero = full.lifecycle_flag.isin(["eol_zero", "pre_launch_zero"])
    full["p_order"] = np.where(full.new_launch.fillna(False).astype(bool), (full.p50 >= 0.5).astype(float),
                               full.p_order.fillna(0.0))
    full.loc[lc_zero, "p_order"] = 0.0
    full["expected_order_month"] = full.p_order >= 0.5
    # required output row vs active demand series (critique 1.3)
    full["series_status"] = np.select(
        [full.new_launch.fillna(False).astype(bool), full.lifecycle_flag.eq("pre_launch_zero"),
         full.lifecycle_flag.eq("eol_zero"), full.lifecycle_flag.eq("eol_rundown"), full.dormant.fillna(False).astype(bool)],
        ["new launch", "pre-launch", "EOL", "EOL run-down", "lost account"], "active")
    full["eol_zeroed"] = full.lifecycle_flag.eq("eol_zero")
    full["dormant"] = full.dormant.fillna(False).astype(bool)
    full["new_launch"] = full.new_launch.fillna(False).astype(bool)
    full["event_adjusted"] = full.event_adjusted.fillna("")
    prices, incs = price_table(master, months)
    full = full.merge(prices, on=["SKU_ID", "Date"], how="left")
    full["revenue_p50_usd"] = (full.point_forecast * full.price_assumed).round(2)
    full["h"] = [per(d) - per(FIRST) + 1 for d in full.Date]

    cols = ["Date", "SKU_ID", "Region", "Family_Code", "Product_Family", "Business_Unit", "SKU_Description",
            "Customer_Name", "Sales_Channel", "Powertrain_Application", "h", "p10", "p50", "p90",
            "point_forecast", "model", "eol_zeroed", "lifecycle_flag", "new_launch", "event_adjusted",
            "dormant", "cyc_k", "cycle", "lgb_l1", "lgb_tweedie", "anchor", "lgb_with_shutdown_flag", "hybrid_lgb", "generative",
            "p50_ev_switch_off", "p50_ev_switch_on", "p50_ev_switch_mix_shift", "macro_multiplier", "p50_base_no_macro", "p_order", "expected_order_month", "series_status", "price_assumed", "revenue_p50_usd"]
    full = full[cols].sort_values(["SKU_ID", "Region", "Date"]).reset_index(drop=True)
    full.to_parquet(OUT / "forecast_full.parquet", index=False)

    sub = test[["Date", "SKU_ID", "Region"]].merge(full[["Date", "SKU_ID", "Region", "point_forecast"]],
                                                     on=["Date", "SKU_ID", "Region"], how="left")
    sub = sub.rename(columns={"point_forecast": "Units_Sold_Forecast"})
    sub.to_csv(ROOT / "submission.csv", index=False)

    hier, checks = hierarchy(full)
    hier.to_parquet(OUT / "forecast_hierarchy.parquet", index=False)
    checks.update({"ev_same_store_growth_12m": ev_growth, "ev_plateau_switch": bool(ev_switch),
                   "ev_same_store_growth_by_window": {str(k): float(v) for k, v in ev_growth_windows.items()},
                   "price_increases_assumed": incs, "shutdown_effect_analogue": eff, "shutdown_effect_p50": mid,
                   "rows": int(len(sub)), "units_total_p50": float(full.point_forecast.sum())})
    with open(OUT / "forecast_checks.json", "w") as fh:
        json.dump(checks, fh, indent=2, default=float)
    return {"rows": len(sub), "units": int(full.point_forecast.sum()), "coherent": checks["coherent"]}


def hierarchy(full: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Bottom-up aggregates (coherent by construction) with empirical aggregate intervals."""
    ratios = pd.read_parquet(OUT / "aggregate_interval_ratios.parquet").set_index(["level", "h_bucket"])
    rows = []
    for lvl, keys in AGG_LEVELS.items():
        g = full.groupby(["Date", "h"] + keys).agg(p50=("point_forecast", "sum"), p50_raw=("p50", "sum"),
                                                    revenue_p50_usd=("revenue_p50_usd", "sum"),
                                                    row_p10_sum=("p10", "sum"), row_p90_sum=("p90", "sum")).reset_index()
        g["level"] = lvl
        g["key"] = g[keys].astype(str).agg("|".join, axis=1) if keys else "Total"
        hb = h_bucket(g.h.to_numpy())
        q = ratios.loc[list(zip([lvl] * len(g), hb))]
        g["p10"] = g.p50 * q.ratio_q10.to_numpy()
        g["p90"] = g.p50 * q.ratio_q90.to_numpy()
        g["p10"] = np.minimum(g.p10, g.p50)
        g["p90"] = np.maximum(g.p90, g.p50)
        rows.append(g[["level", "key", "Date", "h", "p10", "p50", "p90", "p50_raw", "revenue_p50_usd",
                       "row_p10_sum", "row_p90_sum"]])
    h = pd.concat(rows, ignore_index=True)
    tot = h[h.level == "total"].set_index("Date").p50
    checks = {"coherent": True, "levels": {}}
    for lvl in AGG_LEVELS:
        s = h[h.level == lvl].groupby("Date").p50.sum()
        diff = float((s - tot).abs().max())
        checks["levels"][lvl] = {"max_abs_diff_vs_total": diff}
        checks["coherent"] &= diff < 1e-6
    checks["rows_vs_total_diff"] = float(abs(full.point_forecast.sum() - tot.sum()))
    checks["coherent"] &= checks["rows_vs_total_diff"] < 1e-6
    return h, checks
