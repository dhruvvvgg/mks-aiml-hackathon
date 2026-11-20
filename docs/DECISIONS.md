# Decision log

Each entry: date, decision, alternatives considered, evidence. Newest last.

| # | Date | Decision | Alternatives | Evidence |
|---|------|----------|--------------|----------|
| D01 | 2026-11-20 | Work on branch `build/main`; raw files moved to `data/raw/` with `git mv` so history keeps them. | Keep files at root. | Spec section 7 layout. |
| D02 | 2026-11-20 | Python 3.13 with pandas, LightGBM, statsmodels, scikit-learn; versions pinned in `requirements.txt`. statsforecast not used: intermittent methods (Croston, SBA, TSB) are short enough to implement and test directly, which avoids a heavy dependency. | statsforecast, darts. | Only pandas, numpy, pytest pre-installed; own implementations are 30 lines each and unit tested. |
