"""Walk-forward backtest and honest reporting.

The model for each block of test days is trained only on days that closed
before the block starts, then the block is scored. Nothing is tuned on the
test period.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .config import CLASSES, DOWN, NO_CALL, SIDEWAYS, UP, Config
from .features import build_features, daily_returns, labels
from .model import DirectionModel, apply_conflict_haircut, to_call

CORE = ["ret1", "ret5", "ret20", "vol60"]


def dataset(name: str, data: dict, cfg: Config, flows=None, gift=None):
    X = build_features(name, data, flows, gift=gift)
    y = labels(data[name], cfg)
    ret = daily_returns(data[name])
    keep = X[CORE].notna().all(axis=1) & y.notna() & (X.index >= pd.Timestamp(cfg.start))
    return X[keep], y[keep], ret[keep]


def walk_forward(X: pd.DataFrame, y: pd.Series, cfg: Config) -> pd.DataFrame:
    rows, flags = [], []
    n = len(X)
    for start in range(cfg.min_train_days, n, cfg.refit_every):
        lo = 0 if cfg.train_window is None else max(0, start - cfg.train_window)
        model = DirectionModel(cfg).fit(X.iloc[lo:start], y.iloc[lo:start])
        test = X.iloc[start:start + cfg.refit_every]
        p, flag = apply_conflict_haircut(model.predict_proba(test), test, cfg)
        rows.append(p)
        flags.append(flag)
    if not rows:
        return pd.DataFrame(columns=CLASSES)
    proba = pd.concat(rows)
    out = proba.add_prefix("p_")
    out["us_crude_conflict"] = pd.concat(flags)
    out = out.join(to_call(proba, cfg.call_threshold))
    out["actual"] = y.reindex(out.index)
    return out


def wilson(hits: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = hits / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (centre - half, centre + half)


def summarise(preds: pd.DataFrame, ret: pd.Series, y_all: pd.Series,
              thresholds=(0.5, 0.6, 0.7, 0.8)) -> dict:
    """Metrics over the out-of-sample days in ``preds``."""
    days = len(preds)
    actual = preds["actual"]
    res: dict = {
        "test_start": str(preds.index.min().date()),
        "test_end": str(preds.index.max().date()),
        "test_days": days,
        "label_mix": {c: round(float((actual == c).mean()), 3) for c in CLASSES},
        "model_accuracy_all_days": round(float((preds["top_class"] == actual).mean()), 3),
    }
    # Naive baselines on the same days.
    prev = y_all.shift(1).reindex(preds.index)
    res["baseline_always_up"] = round(float((actual == UP).mean()), 3)
    res["baseline_prev_day_label"] = round(float((prev == actual).mean()), 3)
    # Majority class of the training history (known in advance).
    train_major = y_all[y_all.index < preds.index.min()].value_counts().idxmax()
    res["baseline_majority_class"] = {"class": train_major,
                                      "accuracy": round(float((actual == train_major).mean()), 3)}

    by_t = []
    for t in thresholds:
        m = preds["top_prob"] >= t
        n = int(m.sum())
        hits = int((preds.loc[m, "top_class"] == actual[m]).sum())
        lo, hi = wilson(hits, n)
        mix = preds.loc[m, "top_class"].value_counts().to_dict()
        r = ret.reindex(preds.index)[m]
        sign = np.where(preds.loc[m, "top_class"] == UP, 1,
                        np.where(preds.loc[m, "top_class"] == DOWN, -1, 0))
        directional = sign != 0
        by_t.append({
            "threshold": t,
            "calls": n,
            "coverage": round(n / days, 4) if days else 0.0,
            "hits": hits,
            "hit_rate": round(hits / n, 3) if n else None,
            "hit_rate_95ci": [round(lo, 3), round(hi, 3)] if n else None,
            "calls_by_class": {k: int(v) for k, v in mix.items()},
            # Gross close-to-close move in the called direction, before costs.
            "avg_move_in_call_direction_pct": round(float((r[directional] * sign[directional]).mean() * 100), 3)
            if directional.any() else None,
        })
    res["by_threshold"] = by_t

    bins = [0.0, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0001]
    cut = pd.cut(preds["top_prob"], bins, right=False)
    calib = []
    for interval, g in preds.groupby(cut, observed=True):
        calib.append({
            "bin": f"{interval.left:.1f}-{min(interval.right, 1.0):.1f}",
            "days": int(len(g)),
            "mean_predicted": round(float(g["top_prob"].mean()), 3),
            "actual_hit_rate": round(float((g["top_class"] == g["actual"]).mean()), 3),
        })
    res["calibration"] = calib
    if "us_crude_conflict" in preds:
        c = preds["us_crude_conflict"].astype(bool)
        res["us_crude_conflict_days"] = {
            "days": int(c.sum()),
            "top_pick_hit_rate": round(float((preds.loc[c, "top_class"] == actual[c]).mean()), 3) if c.any() else None,
            "up_share_actual": round(float((actual[c] == UP).mean()), 3) if c.any() else None,
        }
    return res


def run(data: dict, cfg: Config, indices, flows=None, gifts=None) -> tuple[dict, dict]:
    summaries, preds_all = {}, {}
    for name in indices:
        X, y, ret = dataset(name, data, cfg, flows, (gifts or {}).get(name))
        preds = walk_forward(X, y, cfg)
        preds["ret"] = ret.reindex(preds.index)
        preds_all[name] = preds
        summaries[name] = summarise(preds, ret, y)
    return summaries, preds_all


def format_report(summaries: dict, cfg: Config) -> str:
    t = cfg.call_threshold
    band = (f"+/-{cfg.band_pct:.2f}%" if cfg.band_mode == "fixed"
            else f"{cfg.band_k} x 60-day volatility")
    lines = ["# MarketPulse walk-forward backtest", "",
             f"Model: {cfg.model} ({cfg.calibration} calibration), retrained every {cfg.refit_every} trading days, "
             f"sideways band {band}, call threshold {t:.0%}.", "",
             "Decision support only, not investment advice. Hit rates are close vs previous close, before costs.", ""]
    for name, s in summaries.items():
        at = next(b for b in s["by_threshold"] if abs(b["threshold"] - t) < 1e-9) \
            if any(abs(b["threshold"] - t) < 1e-9 for b in s["by_threshold"]) else None
        lines += [f"## {name}  ({s['test_start']} to {s['test_end']}, {s['test_days']} days)", ""]
        if at and at["calls"]:
            lines.append(f"**{t:.0%}+ calls: {at['calls']} of {s['test_days']} days "
                         f"({at['coverage']:.1%}); right {at['hits']} times = {at['hit_rate']:.1%} "
                         f"(95% range {at['hit_rate_95ci'][0]:.1%} to {at['hit_rate_95ci'][1]:.1%}).**")
        else:
            lines.append(f"**No {t:.0%}+ calls were made in the test period.**")
        lines += ["",
                  f"Label mix: up {s['label_mix'][UP]:.1%}, sideways {s['label_mix'][SIDEWAYS]:.1%}, "
                  f"down {s['label_mix'][DOWN]:.1%}.",
                  f"Model top pick on every day: {s['model_accuracy_all_days']:.1%} right. "
                  f"Baselines: always up {s['baseline_always_up']:.1%}, "
                  f"yesterday's label {s['baseline_prev_day_label']:.1%}, "
                  f"majority class ({s['baseline_majority_class']['class']}) "
                  f"{s['baseline_majority_class']['accuracy']:.1%}.", "",
                  "| Threshold | Calls | Coverage | Hit rate | 95% range | Avg move in call direction |",
                  "|---|---|---|---|---|---|"]
        for b in s["by_threshold"]:
            hr = f"{b['hit_rate']:.1%}" if b["hit_rate"] is not None else "-"
            ci = (f"{b['hit_rate_95ci'][0]:.1%} to {b['hit_rate_95ci'][1]:.1%}"
                  if b["hit_rate_95ci"] else "-")
            mv = (f"{b['avg_move_in_call_direction_pct']:+.2f}%"
                  if b["avg_move_in_call_direction_pct"] is not None else "-")
            lines.append(f"| {b['threshold']:.0%} | {b['calls']} | {b['coverage']:.1%} | {hr} | {ci} | {mv} |")
        lines += ["", "Calibration (does a 70% call come true 70% of the time?):", "",
                  "| Top probability | Days | Mean predicted | Actually right |", "|---|---|---|---|"]
        for c in s["calibration"]:
            lines.append(f"| {c['bin']} | {c['days']} | {c['mean_predicted']:.1%} | {c['actual_hit_rate']:.1%} |")
        cd = s.get("us_crude_conflict_days")
        if cd and cd["days"]:
            lines += ["", f"US-up-but-crude-up days (confidence cut by {cfg.conflict_haircut:.0%}): {cd['days']}; "
                      f"top pick right {cd['top_pick_hit_rate']:.1%}, index actually closed UP on {cd['up_share_actual']:.1%}."]
        lines.append("")
    return "\n".join(lines)
