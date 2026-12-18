"""Gap log: GIFT Nifty's implied open versus the actual open.

Morning (before 09:15 IST) you record what GIFT Nifty implied; after the
open, or at the post-close run, the actual open is filled in from prices.
A *reversal* is a day where the two point in opposite directions. The
implied gap for the day being predicted is also a model input
(``gift_gap``), so the model learns how much to trust GIFT Nifty.

Rows can be entered in points only (when the reference close isn't known);
then percentages are left empty and the row doesn't feed the model.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

COLUMNS = ["trade_date", "index", "prev_close", "implied_open", "implied_gap_pts", "implied_gap_pct",
           "actual_open", "actual_gap_pts", "actual_gap_pct", "miss_pts", "reversal", "source", "note"]
TEXT = ["trade_date", "index", "reversal", "source", "note"]


def load(path: Path) -> pd.DataFrame:
    path = Path(path)
    if not path.exists():
        return pd.DataFrame({c: pd.Series(dtype="object" if c in TEXT else "float64") for c in COLUMNS})
    df = pd.read_csv(path, dtype={c: "object" for c in TEXT}, keep_default_na=False, na_values=[""])
    return df.reindex(columns=COLUMNS)


def save(df: pd.DataFrame, path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.reindex(columns=COLUMNS).sort_values(["trade_date", "index"]).to_csv(path, index=False)


def _num(x):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else float(x)


def _derive(row: dict) -> dict:
    prev = _num(row.get("prev_close"))
    imp, act = _num(row.get("implied_open")), _num(row.get("actual_open"))
    ip, ap = _num(row.get("implied_gap_pts")), _num(row.get("actual_gap_pts"))
    if prev is not None:
        if imp is not None:
            ip = imp - prev
        if act is not None:
            ap = act - prev
        if ip is not None:
            row["implied_gap_pct"] = round(ip / prev * 100, 6)
        if ap is not None:
            row["actual_gap_pct"] = round(ap / prev * 100, 6)
    row["implied_gap_pts"] = None if ip is None else round(ip, 2)
    row["actual_gap_pts"] = None if ap is None else round(ap, 2)
    if ip is not None and ap is not None:
        row["miss_pts"] = round(ap - ip, 2)
        row["reversal"] = str(bool(np.sign(ip) != np.sign(ap) and ip != 0 and ap != 0))
    return row


def record(path: Path, **fields) -> dict:
    """Add or update one day's row; given fields overwrite, others are kept."""
    df = load(path)
    key = (df["trade_date"] == fields["trade_date"]) & (df["index"] == fields["index"])
    row = df[key].iloc[0].to_dict() if key.any() else {c: None for c in COLUMNS}
    row.update({k: v for k, v in fields.items() if v is not None})
    row = _derive(row)
    df = pd.concat([df[~key], pd.DataFrame([row])], ignore_index=True)
    save(df, path)
    return row


def fill_actual_opens(path: Path, data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Fill prev_close and actual_open from price data where missing."""
    df = load(path)
    for i, r in df.iterrows():
        px = data.get(r["index"])
        if px is None or px.empty:
            continue
        d = pd.Timestamp(r["trade_date"])
        if d not in px.index:
            continue
        row = r.to_dict()
        prior = px["Close"][px.index < d]
        if pd.isna(row.get("prev_close")) and not prior.empty:
            row["prev_close"] = round(float(prior.iloc[-1]), 2)
        if pd.isna(row.get("actual_open")) and pd.notna(px.loc[d, "Open"]):
            row["actual_open"] = round(float(px.loc[d, "Open"]), 2)
        for k, v in _derive(row).items():
            df.at[i, k] = v
    save(df, path)
    return df


def implied_gap_series(path: Path | None, index: str) -> pd.Series:
    """Implied gap (fraction) by trade date, for rows with a percentage."""
    if path is None or not Path(path).exists():
        return pd.Series(dtype=float)
    df = load(path)
    df = df[(df["index"] == index) & df["implied_gap_pct"].notna()]
    return pd.Series(df["implied_gap_pct"].astype(float).values / 100.0,
                     index=pd.to_datetime(df["trade_date"])).sort_index()


def summary(path: Path) -> dict:
    df = load(path)
    both = df[df["reversal"].isin(["True", "False"])]
    return {"days": int(len(both)), "reversals": int((both["reversal"] == "True").sum()),
            "mean_abs_miss_pts": round(float(both["miss_pts"].abs().mean()), 1) if len(both) else None}
