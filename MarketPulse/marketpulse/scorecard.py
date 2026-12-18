"""Daily scorecard: log each morning's calls, settle them after the close.

The log is a CSV (one row per trade date and index) so it diffs cleanly in
git and is easy to open in a spreadsheet.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .backtest import wilson
from .config import NO_CALL
from .features import label

COLUMNS = ["trade_date", "index", "call", "top_class", "top_prob", "p_DOWN", "p_SIDEWAYS", "p_UP",
           "threshold", "band_pct", "model", "model_trained_through", "logged_at_utc",
           "prev_close", "actual_close", "actual_ret_pct", "actual", "hit", "status"]


TEXT = ["trade_date", "index", "call", "top_class", "model", "model_trained_through", "logged_at_utc",
        "actual", "hit", "status"]


def load(path: Path) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        return pd.DataFrame({c: pd.Series(dtype="object" if c in TEXT else "float64") for c in COLUMNS})
    text = {c: "object" for c in TEXT}
    return pd.read_csv(path, dtype=text, keep_default_na=False, na_values=[""]).reindex(columns=COLUMNS)


def save(df: pd.DataFrame, path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df = df.reindex(columns=COLUMNS).sort_values(["trade_date", "index"])
    df.to_csv(path, index=False)


def log_calls(path: Path, calls: list[dict]) -> pd.DataFrame:
    """Upsert the morning's calls. A settled row is never overwritten."""
    df = load(path)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for c in calls:
        key = (df["trade_date"] == c["trade_date"]) & (df["index"] == c["index"])
        if key.any() and (df.loc[key, "status"] == "settled").any():
            continue
        df = df[~key]
        row = {k: c.get(k) for k in COLUMNS}
        row.update(logged_at_utc=now, status="open")
        df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
    save(df, path)
    return df


def settle(path: Path, closes: dict[str, pd.Series]) -> pd.DataFrame:
    """Fill in the actual result for open rows whose close is now known.

    A row whose date has no close while a later close exists is marked
    ``no_session`` (market holiday) and not scored.
    """
    df = load(path)
    for i, row in df.iterrows():
        if row.get("status") != "open":
            continue
        c = closes.get(row["index"])
        if c is None or c.empty:
            continue
        d = pd.Timestamp(row["trade_date"])
        if d not in c.index:
            if c.index.max() > d:
                df.loc[i, "status"] = "no_session"
            continue
        prior = c[c.index < d]
        if prior.empty:
            continue
        prev, close = float(prior.iloc[-1]), float(c.loc[d])
        ret = close / prev - 1
        band = float(row["band_pct"]) / 100.0
        actual = label(ret, band)
        df.loc[i, "prev_close"] = round(prev, 2)
        df.loc[i, "actual_close"] = round(close, 2)
        df.loc[i, "actual_ret_pct"] = round(ret * 100, 3)
        df.loc[i, "actual"] = actual
        df.loc[i, "hit"] = "" if row["call"] == NO_CALL else str(row["call"] == actual)
        df.loc[i, "status"] = "settled"
    save(df, path)
    return df


def report(path: Path, last: int = 10) -> dict:
    df = load(path)
    settled = df[df["status"] == "settled"]
    calls = settled[settled["call"] != NO_CALL]
    hits = int((calls["hit"].astype(str) == "True").sum())
    n = len(calls)
    lo, hi = wilson(hits, n)
    per_index = {}
    for name, g in calls.groupby("index"):
        h = int((g["hit"].astype(str) == "True").sum())
        per_index[name] = {"calls": len(g), "hits": h, "hit_rate": round(h / len(g), 3)}
    top_right = settled["top_class"] == settled["actual"]
    return {
        "settled_rows": int(len(settled)),
        "calls_made": n,
        "call_rate": round(n / len(settled), 3) if len(settled) else None,
        "hits": hits,
        "hit_rate": round(hits / n, 3) if n else None,
        "hit_rate_95ci": [round(lo, 3), round(hi, 3)] if n else None,
        "top_pick_accuracy_all_days": round(float(top_right.mean()), 3) if len(settled) else None,
        "per_index": per_index,
        "recent": df.tail(last)[["trade_date", "index", "call", "top_prob", "actual", "hit", "status"]]
        .replace({np.nan: None}).to_dict(orient="records"),
    }
