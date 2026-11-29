"""Write the two README figures from committed outputs only (no pipeline run).

docs/figures/company_total.png  monthly company-total unconstrained demand to 2026-10
                                (outputs/dashboard/monthly_total.parquet, kind == history) and the forecast P50
                                with the aggregate P10-P90 band, 2026-11..2028-05
                                (outputs/forecast_hierarchy.parquet, level == total)
docs/figures/ablation.png       row WAPE per ablation step, clean subset (outputs/ablation.parquet, the source of
                                docs/generated/ABLATION.md)

Run: python scripts/readme_figures.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.ticker import FuncFormatter  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
FIG = ROOT / "docs" / "figures"
W, H, DPI = 16, 7, 100                       # 1600 x 700 px
HIST, FC, BAND, INK, MUTED, GRID = "#2E5E8C", "#0E7C6B", "#9FD3C7", "#16212B", "#5A6875", "#E3E8EC"

plt.rcParams.update({"font.size": 17, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "xtick.color": INK,
                     "ytick.color": INK, "figure.facecolor": "white", "axes.facecolor": "white"})


def _ts(dates) -> pd.DatetimeIndex:
    return pd.PeriodIndex(list(dates), freq="M").to_timestamp()


def company_total() -> Path:
    m = pd.read_parquet(OUT / "dashboard" / "monthly_total.parquet")
    hist = m[m.kind == "history"].sort_values("Date")
    h = pd.read_parquet(OUT / "forecast_hierarchy.parquet")
    fc = h[h.level == "total"].sort_values("Date")
    fig, ax = plt.subplots(figsize=(W, H), dpi=DPI)
    xh, xf = _ts(hist.Date), _ts(fc.Date)
    ax.fill_between(xf, fc.p10, fc.p90, color=BAND, alpha=0.6, linewidth=0, label="Forecast P10 to P90 (company total)")
    ax.plot(xh, hist.demand, color=HIST, linewidth=2.2, label="Unconstrained demand (history)")
    ax.plot(xf, fc.p50, color=FC, linewidth=2.6, linestyle="--", label="Forecast P50")
    start = xf[0] - pd.Timedelta(days=15)
    ax.axvline(start, color=MUTED, linewidth=1.4, linestyle=":")
    ax.text(start, 0.97, "forecast starts Nov 2026  ", transform=ax.get_xaxis_transform(), va="top", ha="right", color=MUTED)
    ax.set_ylabel("Units per month")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1000:,.0f}k"))
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_ylim(bottom=0)
    ax.grid(axis="y", color=GRID)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="lower left", frameon=False, ncol=3)
    fig.tight_layout()
    p = FIG / "company_total.png"
    fig.savefig(p, dpi=DPI)
    plt.close(fig)
    return p


def ablation() -> Path:
    a = pd.read_parquet(OUT / "ablation.parquet")
    a = a[a.subset == "clean"].sort_values("step")
    labels = [s.split(" ", 1)[1] for s in a.step]
    labels[-1] = labels[-1] + " (final model)"
    fig, ax = plt.subplots(figsize=(W, H), dpi=DPI)
    y = range(len(a))
    colors = [MUTED] * 2 + [HIST] * (len(a) - 3) + [FC]
    ax.barh(list(y), a.row_wape, color=colors, height=0.68)
    for i, v in zip(y, a.row_wape):
        ax.text(v + 0.003, i, f"{v:.3f}", va="center", color=INK)
    ax.set_yticks(list(y), labels)
    ax.invert_yaxis()                       # seasonal naive at the top, final model at the bottom
    ax.set_xlabel("Row WAPE on the rolling-origin backtest (lower is better)")
    ax.set_xlim(0, float(a.row_wape.max()) * 1.12)
    ax.grid(axis="x", color=GRID)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    p = FIG / "ablation.png"
    fig.savefig(p, dpi=DPI)
    plt.close(fig)
    return p


if __name__ == "__main__":
    FIG.mkdir(parents=True, exist_ok=True)
    for p in (company_total(), ablation()):
        print(p.relative_to(ROOT))
