"""Synthetic market data with a known, modest amount of predictability.

Used by the tests and by ``--synthetic`` runs, so the whole pipeline can be
exercised without network access. Numbers produced from it say nothing
about real markets.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .data import ALL_TICKERS


def _ohlc(close: np.ndarray, open_: np.ndarray, rng, idx) -> pd.DataFrame:
    hi = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, 0.004, len(close))))
    lo = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, 0.004, len(close))))
    return pd.DataFrame({"Open": open_, "High": hi, "Low": lo, "Close": close}, index=idx)


def generate(n_days: int = 2600, seed: int = 7, start: str = "2015-01-01") -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(start, periods=n_days)
    us = rng.normal(0.0004, 0.010, n_days)          # US close-to-close, day d
    asia_gap = 0.4 * np.r_[0, us[:-1]] + rng.normal(0, 0.004, n_days)
    # Indian day-t return reacts to the US close of t-1 and the Asian open of t.
    india = 0.45 * np.r_[0, us[:-1]] + 0.5 * asia_gap + rng.normal(0.0003, 0.007, n_days)
    out: dict[str, pd.DataFrame] = {}

    def series(rets, base):
        c = base * np.cumprod(1 + rets)
        o = np.r_[base, c[:-1]] * (1 + rng.normal(0, 0.002, n_days))
        return _ohlc(c, o, rng, idx)

    out["NIFTY"] = series(india, 10000)
    out["SENSEX"] = series(india * 0.98 + rng.normal(0, 0.001, n_days), 33000)
    out["BANKNIFTY"] = series(india * 1.3 + rng.normal(0, 0.004, n_days), 25000)
    out["SPX"] = series(us, 2000)
    out["NASDAQ"] = series(us * 1.2 + rng.normal(0, 0.003, n_days), 5000)
    out["BRENT"] = series(rng.normal(0, 0.02, n_days), 60)
    out["USDINR"] = series(rng.normal(0, 0.003, n_days), 70)
    out["INDIAVIX"] = series(rng.normal(0, 0.05, n_days), 15)
    for name, base in (("NIKKEI", 20000), ("HANGSENG", 24000)):
        df = series(rng.normal(0, 0.009, n_days), base)
        df["Open"] = df["Close"].shift(1).fillna(base) * (1 + asia_gap)
        out[name] = df
    assert set(out) == set(ALL_TICKERS)
    return out
