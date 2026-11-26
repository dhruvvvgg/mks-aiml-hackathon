"""Customer-level generative forecast (Monte-Carlo simulation of each series' orders).

generate(D, o, H, sids, n_draws, seed) simulates the future order stream of every series from data up to
column o only (celeris.models.history(D, o), the causal one-off cap) and summarises the draws.

Generator rules used (found on the synthetic demand panel):
  * order slots      - each series has a deterministic order pattern (period k + mask, celeris.cycles.fit_cycle on the
                       last 12, else 24, known months); an order is expected only at pattern slots.
  * closure month    - a series x calendar-month cell that was empty in >= `clos_rate` of its >= `clos_min` expected
                       slots is a closure month (the customer's yearly shutdown); the zero probability of every cell is
                       the Beta-shrunk own rate (prior: region x month). The month after a monthly series' closure month
                       carries a pooled catch-up factor (orders at ~1.3-1.4x level).
  * size ~ coverage  - an order's size is proportional to the number of months its slot covers (months since the
                       previous slot), so monthly-equivalent volume is conserved across cycles.
  * level            - mean of the normalised orders (order / (seasonal x coverage x age ramp x catch-up)) of the last
                       `level_window` months; isolated extremes capped at 3x the series median. Levels are close to
                       stationary, so a long window beats the last few months.
  * seasonality      - one log shape per region x calendar month (+ holiday-day fraction covariate for APAC/MEA,
                       ridge-shrunk to the global shape). Holiday dates are calendar facts known in advance.
  * age ramp         - series younger than ~2 years order less: 1 - 0.72 exp(-age / 6.5).
  * trend            - powertrain class growth relative to Universal (mature series, last 12 vs prior 12 months),
                       damped by `trend_damp`, applied as exp(damp x growth x years ahead), clipped to [0.6, 1.6].
  * noise            - multiplicative, iid, empirical standardised log shape; log-variance a + b / level (prior, fitted
                       by group) blended with the series' own variance; plus a per-draw level shock (own standard
                       error + horizon term, sig0 / sig1).
  * one-offs         - spike-flagged orders (already confirmed by the origin) are excluded from the level (history()
                       caps them); future one-offs occur with the observed frequency and observed multiples.
  * lost accounts    - last 6 known months all zero after earlier orders -> all-zero forecast.

Deterministic: one numpy Generator seeded with seed + o per call. Output is in units, not rescaled to any total.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, replace
from functools import lru_cache

import numpy as np
import pandas as pd

from .cycles import expected_order, fit_cycle
from .data import HORIZON, Data
from .models import history
from .paths import CLEAN

RAMP_TAU, RAMP_DEPTH = 6.5, 0.72
_HOL_REGIONS = ("Asia Pacific", "Middle East & Africa")


@dataclass(frozen=True)
class Params:
    """Free parameters (re-chosen on the three early backtest origins, see the port report)."""
    trend_damp: float = 0.5
    level_window: int = 24
    sig0: float = 0.03
    sig1: float = 0.05
    clos_rate: float = 0.6      # zero share of a cell's expected slots that marks a closure month
    clos_min: int = 2           # ... with at least this many expected observations
    reg_shrink: float = 300.0   # ridge strength of the region seasonal shape toward the global one
    a_closure: float = 1.0      # Beta prior weight of the region x month closure rate


DEFAULT = Params()


def ramp(age):
    return 1 - RAMP_DEPTH * np.exp(-np.maximum(age, 0) / RAMP_TAU)


def gap_weights(k: int, mask: int) -> np.ndarray:
    """Months covered by the order at each position of the period (months since the previous slot)."""
    if k == 0:
        return np.ones(1)
    pos = [p for p in range(k) if (mask >> p) & 1]
    w = np.zeros(k)
    for j, p in enumerate(pos):
        w[p] = (p - pos[j - 1]) % k or k
    return w


@lru_cache(maxsize=1)
def _holiday_events() -> pd.DataFrame | None:
    f = CLEAN / "events_clean.parquet"
    if not f.exists():
        return None
    ev = pd.read_parquet(f)
    return ev[(ev.Event_Type == "Holiday") & ev.Scope_Region.isin(_HOL_REGIONS)][["Scope_Region", "Start_Day", "End_Day"]]


def holiday_frac(t0: int, n_months: int) -> dict:
    """region -> array[n_months]: holiday days (/10) of the region's Holiday events falling in each month."""
    ev = _holiday_events()
    out = {}
    if ev is None:
        return out
    for rg, g in ev.groupby("Scope_Region"):
        a = np.zeros(n_months)
        for s, e in zip(g.Start_Day, g.End_Day):
            for d in pd.date_range(s, e):
                o = pd.Period(d, "M").ordinal - t0
                if 0 <= o < n_months:
                    a[o] += 1
        out[rg] = a / 10.0
    return out


class _Sim:
    def __init__(self, D: Data, p: Params, H: int):
        self.D, self.p, self.H = D, p, H
        self.T = D.T
        self.cal_all = (D.t0 + np.arange(self.T + H + 24)) % 12
        self.hol = holiday_frac(D.t0, self.T + H + 24)
        self.reg = D.keys.Region.astype(str).to_numpy()
        self.pt = D.keys.Powertrain_Application.astype(str).to_numpy()
        self.regs = sorted(set(self.reg))
        self.ridx = np.array([self.regs.index(r) for r in self.reg])

    # ---------------------------------------------------------------- fits --
    def fit_cycles(self, Z):
        n = Z.shape[0]
        K = np.zeros(n, int); MK = np.zeros(n, int); dorm = np.zeros(n, bool); first = np.full(n, 10 ** 6)
        for i in range(n):
            ok = ~np.isnan(Z[i]); t = np.flatnonzero(ok)
            if len(t) == 0:
                continue
            x = Z[i, ok]; first[i] = t[0]
            if len(x) >= 6 and (x[-6:] == 0).all() and (x > 0).any():
                dorm[i] = True
                continue
            k, m, _ = fit_cycle(t[-12:], x[-12:] > 0)
            if k == 0 and len(t) > 12:
                k, m, _ = fit_cycle(t[-24:], x[-24:] > 0)
            K[i], MK[i] = k, m
        return K, MK, dorm, first

    @staticmethod
    def age_arr(first, c):
        """Age in months at column c; series observed from column 0 are treated as mature."""
        return np.where(first == 0, 120, c - first)

    def fit_seasonal(self, Z, o, K, first, dorm):
        """Region log index [region, 12] and holiday coefficient [region]."""
        T1 = o + 1
        g_none = np.zeros(12)
        reg_idx = np.zeros((len(self.regs), 12)); beta = np.zeros(len(self.regs))
        mon = (K == 1) & ~dorm
        if T1 < 36 or not mon.any():
            return reg_idx, beta
        X = np.where(Z[:, :T1] > 0, Z[:, :T1], np.nan)
        lv = pd.DataFrame(X.T).rolling(25, center=True, min_periods=8).mean().to_numpy().T
        with np.errstate(all="ignore"):
            lr = np.log(X / lv)
        cc = np.arange(T1)
        age = self.age_arr(first[:, None], cc[None, :])
        yr = 2019 + cc // 12
        ok = np.isfinite(lr) & mon[:, None] & (age >= 24) & (np.abs(lr) < 1.5) & (yr[None, :] != 2020)
        full = np.array([(yr == y).sum() == 12 for y in yr])
        ok &= full[None, :]
        ii, tt = np.nonzero(ok)
        if len(ii) == 0:
            return reg_idx, beta
        df = pd.DataFrame({"r": self.ridx[ii], "f": D_fam(self.D)[ii], "cal": self.cal_all[tt], "yr": yr[tt],
                           "lr": lr[ii, tt], "t": tt})
        df["lr0"] = df.lr - df.groupby(["r", "f", "yr"]).lr.transform("mean")
        g_idx = df.groupby("cal").lr0.mean().reindex(range(12)).fillna(0).to_numpy()
        for ri, rg in enumerate(self.regs):
            d = df[df.r == ri]
            n = len(d)
            if n < 50:
                reg_idx[ri] = g_idx
                continue
            Xd = np.zeros((n, 13)); Xd[np.arange(n), d.cal.to_numpy()] = 1
            use_h = rg in self.hol
            if use_h:
                Xd[:, 12] = self.hol[rg][d.t.to_numpy()]
            else:
                Xd = Xd[:, :12]
            lam = self.p.reg_shrink / 12
            A = Xd.T @ Xd + lam * np.eye(Xd.shape[1]); b = Xd.T @ d.lr0.to_numpy()
            prior = np.zeros(Xd.shape[1]); prior[:12] = g_idx
            coef = np.linalg.solve(A, b + lam * prior)
            reg_idx[ri] = coef[:12]
            if use_h:
                beta[ri] = coef[12]
        return reg_idx, beta

    def seas_matrix(self, reg_idx, beta, cols):
        cols = np.asarray(cols)
        L = reg_idx[self.ridx][:, self.cal_all[cols]]
        hol = np.zeros((len(self.regs), len(cols)))
        for ri, rg in enumerate(self.regs):
            if rg in self.hol:
                hol[ri] = beta[ri] * self.hol[rg][cols]
        return np.exp(L + hol[self.ridx])

    def pt_trend(self, Z, o, dorm, first):
        """Relative log growth of each series' powertrain class vs Universal (mature series, last 12 vs prior 12)."""
        T1 = o + 1
        n = Z.shape[0]
        if T1 < 24:
            return np.zeros(n)
        mature = (first == 0) | (T1 - first >= 36)
        a = np.nansum(Z[:, T1 - 12:T1], axis=1); b = np.nansum(Z[:, T1 - 24:T1 - 12], axis=1)
        full = (~np.isnan(Z[:, T1 - 24:T1])).all(1)
        s = mature & full & (a > 0) & (b > 0) & ~dorm
        g = {}
        for pt in ("EV", "ICE", "Universal"):
            m = s & (self.pt == pt)
            g[pt] = np.log(a[m].sum() / b[m].sum()) if m.sum() > 20 else 0.0
        return np.array([g.get(pt, g["Universal"]) - g["Universal"] for pt in self.pt])

    # ------------------------------------------------------------ forecast --
    def run(self, o, n_draws, seed, sids):
        D, p, H = self.D, self.p, self.H
        Z = history(D, o)
        n = Z.shape[0]
        T1 = o + 1
        K, MK, dorm, first = self.fit_cycles(Z)
        reg_idx, beta = self.fit_seasonal(Z, o, K, first, dorm)
        cols_h = np.arange(o + 1, o + H + 1)
        S_h = self.seas_matrix(reg_idx, beta, cols_h)
        cal_h = (D.t0 + cols_h) % 12
        cc = np.arange(T1); cal_c = (D.t0 + cc) % 12

        exp_hist = np.zeros((n, T1), bool); gw_hist = np.ones((n, T1))
        for i in range(n):
            if dorm[i] or np.isnan(Z[i, :T1]).all():
                continue
            k, m = K[i], MK[i]
            exp_hist[i] = expected_order(cc, k, m) if k > 0 else True
            if k > 0:
                gw_hist[i] = gap_weights(k, m)[cc % k]
        known = ~np.isnan(Z[:, :T1]); zero = Z[:, :T1] == 0

        # closure cells: expected slots only
        Ez = exp_hist & known
        n_cell = np.zeros((n, 12)); zeros_cell = np.zeros((n, 12))
        for c in range(12):
            sel = cal_c == c
            n_cell[:, c] = Ez[:, sel].sum(1)
            zeros_cell[:, c] = (Ez[:, sel] & zero[:, sel]).sum(1)
        q_rm = np.zeros((len(self.regs), 12))
        for ri in range(len(self.regs)):
            s = (self.ridx == ri) & ~dorm
            q_rm[ri] = (zeros_cell[s].sum(0) + 0.5) / (n_cell[s].sum(0) + 50.0)
        pz_cell = np.maximum((zeros_cell + p.a_closure * q_rm[self.ridx]) / (n_cell + p.a_closure), 0.002)
        isclos = (n_cell >= p.clos_min) & (zeros_cell / np.maximum(n_cell, 1) >= p.clos_rate)

        # catch-up month (k == 1 series): month after the closure month
        S_hist = self.seas_matrix(reg_idx, beta, cc)
        catch_pos = np.zeros((n, T1), bool)
        for i in np.flatnonzero(isclos.any(1) & (K == 1)):
            catch_pos[i] = np.isin(cal_c, (np.flatnonzero(isclos[i]) + 1) % 12) & (cc > 0)
        lo = max(0, T1 - p.level_window)
        rp = ramp(self.age_arr(first[:, None], cc[None, :]))
        pos = (Z[:, :T1] > 0) & exp_hist
        base = S_hist * gw_hist * rp
        with np.errstate(all="ignore"):
            ratio_all = np.where(pos & (K[:, None] == 1), Z[:, :T1] / base, np.nan)
        cu_num, cu_den = [], []
        for i in np.flatnonzero(catch_pos.any(1)):
            a = ratio_all[i][catch_pos[i]]; b = ratio_all[i][~catch_pos[i] & pos[i]]
            a = a[np.isfinite(a)]; b = b[np.isfinite(b)]
            if len(a) and len(b):
                cu_num.append(a.mean()); cu_den.append(b.mean())
        catch = float(np.clip(np.mean(np.array(cu_num) / np.array(cu_den)), 1.0, 1.6)) if len(cu_num) > 20 else 1.0
        base = base * np.where(catch_pos, catch, 1.0)
        with np.errstate(all="ignore"):
            norm = np.where(pos, Z[:, :T1] / base, np.nan)
        normw = norm[:, lo:]

        # level, hit rate (no pattern), own log-sd
        Mi = np.zeros(n); sig = np.zeros(n); nord = np.zeros(n); hit = np.ones(n)
        for i in range(n):
            v = normw[i]; v = v[np.isfinite(v)]
            if dorm[i] or len(v) == 0:
                continue
            if K[i] == 0:
                allv = Z[i, lo:T1]; allv = allv[~np.isnan(allv)]
                hit[i] = max((allv > 0).mean(), 0.05)
            v = np.minimum(v, 3 * np.median(v))
            Mi[i] = v.mean(); nord[i] = len(v)
            lv_ = np.log(np.maximum(v, 1e-6)); sig[i] = lv_.std() if len(v) >= 6 else np.nan

        # noise prior var = a + b / order size, by group (MEA vs other)
        gwm = np.array([gap_weights(k, m).mean() if k > 0 else 1.0 for k, m in zip(K, MK)])
        size_ord = Mi * gwm
        prior_var = np.zeros(n)
        mea = self.reg == "Middle East & Africa"
        for grp in (mea, ~mea):
            s = grp & np.isfinite(sig) & (nord >= 10) & (size_ord > 0)
            if s.sum() < 30:
                prior_var[grp] = 0.12
                continue
            Xd = np.c_[np.ones(s.sum()), 1.0 / size_ord[s]]
            coef = np.maximum(np.linalg.lstsq(Xd, sig[s] ** 2, rcond=None)[0], [0.02, 0.0])
            prior_var[grp] = np.maximum(coef[0] + coef[1] / np.maximum(size_ord[grp], 1.0), 0.03)
        w_own = np.where(np.isfinite(sig), nord / (nord + 15.0), 0.0)
        sig_f = np.clip(np.sqrt(w_own * np.nan_to_num(sig) ** 2 + (1 - w_own) * prior_var), 0.12, 0.9)

        # standardised log-residual pool
        pool = []
        for i in range(n):
            v = normw[i]; v = v[np.isfinite(v)]
            if dorm[i] or len(v) < 10 or Mi[i] <= 0:
                continue
            lv_ = np.log(np.maximum(np.minimum(v, 3 * np.median(v)), 1e-6))
            pool.append((lv_ - lv_.mean()) / max(lv_.std(), 1e-3))
        pool = np.concatenate(pool) if pool else np.random.default_rng(0).standard_normal(2000)
        pool = (pool - pool.mean()) / max(pool.std(), 1e-6)
        sg = np.linspace(0.05, 1.0, 40); mg = np.array([np.exp(s_ * pool).mean() for s_ in sg])

        # one-off orders
        Yo, Yto = D.Y[:, :T1], D.Yt[:, :T1]
        with np.errstate(all="ignore"):
            spike_flag = (D.KT[:, :T1] <= o) & (Yo > 1.5 * np.nan_to_num(Yto) + 1e-9)
            p_sp = spike_flag.sum() / max((Z[:, :T1] > 0).sum(), 1)
            sp_mult = Yo[spike_flag] / np.maximum(Yto[spike_flag], 1e-9)
        sp_mult = sp_mult[np.isfinite(sp_mult) & (sp_mult > 2)]
        if len(sp_mult) < 5:
            sp_mult = np.array([5.0, 6.0, 8.0])

        tf = self.pt_trend(Z, o, dorm, first)
        delta = (cols_h - (o - p.level_window / 2.0)) / 12.0
        trend_f = np.clip(np.exp(p.trend_damp * tf[:, None] * delta[None, :]), 0.6, 1.6)
        rp_h = ramp(self.age_arr(first[:, None], cols_h[None, :]))

        rng = np.random.default_rng(seed + o)
        N = n_draws
        mean = np.zeros((n, H)); p10 = np.zeros((n, H)); p50 = np.zeros((n, H)); p90 = np.zeros((n, H))
        pord = np.zeros((n, H))
        sel = np.ones(n, bool) if sids is None else np.isin(D.keys.sid.to_numpy(), np.asarray(list(sids)))
        for i0 in range(0, n, 400):
            idx = np.arange(i0, min(n, i0 + 400)); m = len(idx)
            Mx = Mi[idx]
            live = (~dorm[idx]) & (Mx > 0)
            E = np.ones((m, H), bool); G = np.ones((m, H)); cu = np.ones((m, H))
            for a, i in enumerate(idx):
                k, mk = K[i], MK[i]
                if k > 0:
                    E[a] = expected_order(cols_h, k, mk)
                    G[a] = gap_weights(k, mk)[cols_h % k]
                if k == 1 and isclos[i].any():
                    cu[a] = np.where(np.isin(cal_h, (np.flatnonzero(isclos[i]) + 1) % 12), catch, 1.0)
            pz = pz_cell[idx][:, cal_h]
            pocc = np.where(K[idx][:, None] > 0, E * (1 - pz), hit[idx][:, None] * (1 - pz))
            sz = Mx[:, None] * G * S_h[idx] * rp_h[idx] * trend_f[idx] * cu
            pord[idx] = pocc * live[:, None]
            occ = rng.random((m, N, H)) < pocc[:, None, :]
            z = pool[rng.integers(0, len(pool), (m, N, H))]
            sgi = sig_f[idx][:, None, None]
            noise = np.exp(sgi * z) / np.interp(sgi, sg, mg)
            lvl_sd = np.sqrt(p.sig0 ** 2 + sig_f[idx] ** 2 / np.maximum(nord[idx], 1))[:, None, None]
            hh = (np.arange(1, H + 1) / 12.0)[None, None, :]
            sh = np.sqrt(lvl_sd ** 2 + (p.sig1 ** 2) * hh)
            shock = np.exp(sh * rng.standard_normal((m, N, 1)) - 0.5 * sh ** 2)
            spk = rng.random((m, N, H)) < p_sp
            mult = np.where(spk, sp_mult[rng.integers(0, len(sp_mult), (m, N, H))], 1.0)
            draws = occ * sz[:, None, :] * noise * shock * mult * live[:, None, None]
            mean[idx] = draws.mean(1)
            q = np.quantile(draws, [0.1, 0.5, 0.9], axis=1)
            p10[idx], p50[idx], p90[idx] = q[0], q[1], q[2]
        return mean, p10, p50, p90, sel, pord


def D_fam(D: Data) -> np.ndarray:
    f = D.keys.Family_Code.astype(str).to_numpy()
    u = {v: i for i, v in enumerate(sorted(set(f)))}
    return np.array([u[v] for v in f])


def generate(D: Data, o: int, H: int = HORIZON, sids=None, n_draws: int = 300, seed: int = 7,
             params: Params | None = None, **overrides) -> pd.DataFrame:
    """Simulated forecast for months o+1 .. o+H. Columns: sid, h, mean, median, p10, p90 (units, unrescaled) and p_order, the
    model's probability that an order falls in the month (slot probability x not-closed probability).

    o is the column index of the origin (D.col('2024-04')); only data with column <= o is used.
    Draws are generated for all series (pooled statistics need them) and `sids` only filters the output, so a
    series' forecast does not depend on which other sids are requested. Parameter overrides, e.g.
    trend_damp=0.25, replace fields of `params` (default DEFAULT)."""
    p = replace(params or DEFAULT, **overrides)
    mean, p10, p50, p90, sel, pord = _Sim(D, p, H).run(o, n_draws, seed, sids)
    ids = D.keys.sid.to_numpy()[sel]
    n = len(ids)
    return pd.DataFrame({"sid": np.repeat(ids, H), "h": np.tile(np.arange(1, H + 1), n),
                         "mean": mean[sel].ravel(), "median": p50[sel].ravel(),
                         "p10": p10[sel].ravel(), "p90": p90[sel].ravel(),
                         "p_order": pord[sel].ravel()})
