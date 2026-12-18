"""Pre-open features, built so that nothing after 9:10 AM IST leaks in.

Each row is indexed by the Indian trading day being predicted (the target
day). For target day t a row only uses:

* the index's own prices up to and including day t-1;
* other markets' closes dated strictly before t (US, Brent, USD/INR, VIX);
* Asian markets' *opening* price on day t (they open before 9:10 IST);
* FII/DII flows dated strictly before t (published after the t-1 close).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import ASIA_OPEN, GLOBAL_CLOSE, INDICES, Config, DOWN, SIDEWAYS, UP


def asof_prior(targets: pd.DatetimeIndex, s: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Value of ``s`` at its latest date strictly before each target date,
    plus how many calendar days old that value is."""
    s = s.dropna().sort_index()
    if s.empty:
        nan = pd.Series(np.nan, index=targets)
        return nan, nan
    pos = s.index.searchsorted(targets, side="left") - 1
    ok = pos >= 0
    vals = np.full(len(targets), np.nan)
    age = np.full(len(targets), np.nan)
    vals[ok] = s.values[pos[ok]]
    age[ok] = (targets[ok] - s.index[pos[ok]]).days
    return pd.Series(vals, index=targets), pd.Series(age, index=targets)


def index_features(df: pd.DataFrame) -> pd.DataFrame:
    """Features from the index's own history, shifted so row t uses data
    through t-1 only."""
    c, h, l = df["Close"], df["High"], df["Low"]
    r = c.pct_change()
    span = (h - l).replace(0, np.nan)
    f = pd.DataFrame(index=df.index)
    f["ret1"] = r
    f["ret2"] = c.pct_change(2)
    f["ret5"] = c.pct_change(5)
    f["ret20"] = c.pct_change(20)
    f["ma20_gap"] = c / c.rolling(20).mean() - 1
    f["ma50_gap"] = c / c.rolling(50).mean() - 1
    f["vol10"] = r.rolling(10).std()
    f["vol60"] = r.rolling(60).std()
    f["range1"] = (h - l) / c
    f["clv1"] = ((c - l) - (h - c)) / span  # where in the day's range it closed
    f["up_days5"] = (r > 0).astype(float).rolling(5).sum()
    return f.shift(1)


def make_targets(index_df: pd.DataFrame, next_day: pd.Timestamp | None = None) -> pd.DataFrame:
    """Index frame with an empty row appended for ``next_day`` (prediction)."""
    if next_day is None:
        return index_df
    next_day = pd.Timestamp(next_day).normalize()
    base = index_df[index_df.index < next_day]
    extra = pd.DataFrame(np.nan, index=pd.DatetimeIndex([next_day]), columns=index_df.columns)
    return pd.concat([base, extra])


def build_features(name: str, data: dict[str, pd.DataFrame], flows: pd.DataFrame | None = None,
                   next_day: pd.Timestamp | None = None, gift: pd.Series | None = None) -> pd.DataFrame:
    idx = make_targets(data[name], next_day)
    targets = idx.index
    X = index_features(idx)

    # Other Indian indices' previous-day returns (their t-1 close is known).
    for other in INDICES:
        if other == name or data[other].empty:
            continue
        r = data[other]["Close"].pct_change()
        X[f"{other.lower()}_ret1"], _ = asof_prior(targets, r)

    for g in GLOBAL_CLOSE:
        df = data.get(g)
        if df is None or df.empty:
            X[f"{g.lower()}_ret1"] = np.nan
            continue
        c = df["Close"]
        X[f"{g.lower()}_ret1"], age = asof_prior(targets, c.pct_change())
        X[f"{g.lower()}_ret5"], _ = asof_prior(targets, c.pct_change(5))
        if g == "SPX":
            X["us_age_days"] = age  # >1 on Mondays and after US holidays
        if g == "INDIAVIX":
            X["indiavix_level"], _ = asof_prior(targets, c)

    for a in ASIA_OPEN:
        df = data.get(a)
        col = f"{a.lower()}_open_gap"
        if df is None or df.empty:
            X[col] = np.nan
            continue
        prev_close = df["Close"].shift(1)
        gap = (df["Open"] / prev_close - 1).reindex(targets)  # same-day open only
        X[col] = gap.values

    if flows is not None and not flows.empty:
        scale = flows.abs().rolling(60, min_periods=20).mean()
        norm = flows / scale
        X["fii_net"], _ = asof_prior(targets, norm["fii_net"])
        X["dii_net"], _ = asof_prior(targets, norm["dii_net"])

    # US rallied while crude also rose: positive only when both were up.
    if "spx_ret1" in X and "brent_ret1" in X:
        X["us_crude_conflict"] = np.minimum(X["spx_ret1"], X["brent_ret1"]).clip(lower=0)

    # GIFT Nifty implied gap for the day itself (known before 09:15), from
    # the gap log. Empty for days nobody logged.
    if gift is not None and not gift.empty:
        X["gift_gap"] = gift[~gift.index.duplicated(keep="last")].reindex(targets).values

    X["dow"] = targets.dayofweek.astype(float)
    return X


def daily_returns(index_df: pd.DataFrame) -> pd.Series:
    return index_df["Close"].pct_change()


def band_series(index_df: pd.DataFrame, cfg: Config) -> pd.Series:
    """Sideways band (as a fraction) for each day, known before the open."""
    r = daily_returns(index_df)
    if cfg.band_mode == "vol":
        return cfg.band_k * r.rolling(60).std().shift(1)
    if cfg.band_mode == "fixed":
        return pd.Series(cfg.band_pct / 100.0, index=index_df.index)
    raise ValueError(f"unknown band_mode {cfg.band_mode!r}")


def label(ret: float, band: float) -> str | None:
    if ret is None or band is None or np.isnan(ret) or np.isnan(band):
        return None
    if ret >= band:
        return UP
    if ret <= -band:
        return DOWN
    return SIDEWAYS


def labels(index_df: pd.DataFrame, cfg: Config) -> pd.Series:
    r = daily_returns(index_df)
    b = band_series(index_df, cfg)
    return pd.Series([label(x, y) for x, y in zip(r.values, b.values)], index=index_df.index,
                     dtype="object")
