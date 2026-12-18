"""Market data loading.

Prices come from Yahoo Finance through ``yfinance`` and are cached as CSV so
that the backtest, the daily call and the scorecard all read the same data.
FII/DII flows have no reliable free historical API (NSE's site blocks
automated clients), so they are read from an optional CSV you maintain.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

import pandas as pd

from .config import ASIA_OPEN, GLOBAL_CLOSE, INDICES

log = logging.getLogger(__name__)

OHLC = ["Open", "High", "Low", "Close"]
ALL_TICKERS = {**INDICES, **GLOBAL_CLOSE, **ASIA_OPEN}


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=OHLC)
    if isinstance(df.columns, pd.MultiIndex):
        df = df.copy()
        df.columns = df.columns.get_level_values(0)
    df = df[[c for c in OHLC if c in df.columns]].copy()
    df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    df = df.dropna(subset=["Close"])
    # Yahoo sometimes reports 0 for missing opens/highs/lows.
    for c in ("Open", "High", "Low"):
        if c in df:
            df.loc[df[c] <= 0, c] = pd.NA
    return df.astype(float)


def download(start: str, end: str | None = None, tickers: dict | None = None,
             retries: int = 3) -> dict[str, pd.DataFrame]:
    """Download daily OHLC for every ticker. Returns {name: DataFrame}."""
    import yfinance as yf  # imported lazily so tests run without network

    tickers = tickers or ALL_TICKERS
    out: dict[str, pd.DataFrame] = {}
    for name, ticker in tickers.items():
        df = None
        for attempt in range(1, retries + 1):
            try:
                df = yf.download(ticker, start=start, end=end, auto_adjust=False,
                                 progress=False, threads=False)
                if df is not None and not df.empty:
                    break
            except Exception as exc:  # network hiccups, rate limits
                log.warning("%s (%s) attempt %d failed: %s", name, ticker, attempt, exc)
            time.sleep(2 * attempt)
        out[name] = _clean(df)
        if out[name].empty:
            log.warning("No data for %s (%s); its features will be imputed.", name, ticker)
    return out


def save_cache(data: dict[str, pd.DataFrame], cache_dir: Path) -> None:
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    for name, df in data.items():
        df.to_csv(cache_dir / f"{name}.csv", index_label="Date")


def load_cache(cache_dir: Path) -> dict[str, pd.DataFrame]:
    cache_dir = Path(cache_dir)
    out = {}
    for name in ALL_TICKERS:
        p = cache_dir / f"{name}.csv"
        if p.exists():
            df = pd.read_csv(p, index_col="Date", parse_dates=["Date"])
            out[name] = _clean(df)
        else:
            out[name] = pd.DataFrame(columns=OHLC)
    missing = [n for n in INDICES if out[n].empty]
    if missing:
        raise FileNotFoundError(
            f"No cached data for {missing} in {cache_dir}. Run `python -m marketpulse fetch` first.")
    return out


def load_flows(path: Path | None) -> pd.DataFrame | None:
    """Optional FII/DII provisional cash-market flows, in Rs crore.

    CSV columns: date, fii_net, dii_net (one row per trading day, as NSE
    publishes after the close). Returns None if the file is absent.
    """
    if path is None or not Path(path).exists():
        return None
    df = pd.read_csv(path, parse_dates=["date"]).set_index("date").sort_index()
    df.index = df.index.normalize()
    return df[["fii_net", "dii_net"]].astype(float)
