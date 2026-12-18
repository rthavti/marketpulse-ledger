"""Command line entry point: ``python -m marketpulse <command>``.

Commands
  fetch       download prices into the cache
  backtest    walk-forward backtest, writes reports/backtest_summary.{md,json}
  train       move the model's training cut-off to the last close (weekly)
  predict     make today's pre-open calls and log them to the scorecard
  postclose   score today's calls against the close and print the scorecard
  scorecard   print the running scorecard
  gapcheck    log GIFT Nifty's implied open vs the actual open (gap reversals)
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import fields
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from . import backtest as bt
from . import gaps as gp
from . import scorecard as sc
from .config import INDICES, NO_CALL, PKG_ROOT, Config
from .data import download, load_cache, load_flows, save_cache
from .features import build_features, labels
from .model import DirectionModel, apply_conflict_haircut, to_call

IST = timezone(timedelta(hours=5, minutes=30))
DISCLAIMER = "Decision support only, not investment advice. The trading decision is yours."


def _paths(args) -> dict:
    root = Path(args.root)
    return {
        "cache": Path(args.cache) if args.cache else root / "data" / "cache",
        "flows": Path(args.flows) if args.flows else root / "data" / "fii_dii_flows.csv",
        "state": root / "models" / "state.json",
        "scorecard": root / "scorecard" / "calls.csv",
        "gaps": root / "scorecard" / "gaps.csv",
        "reports": root / "reports",
    }


def _cfg(args) -> Config:
    cfg = Config()
    for f in fields(Config):
        v = getattr(args, f.name, None)
        if v is not None:
            setattr(cfg, f.name, v)
    return cfg


def _data(args, p):
    if args.synthetic:
        from .synthetic import generate
        return generate()
    if args.refresh:
        data = download(start=Config.start)
        save_cache(data, p["cache"])
        return data
    return load_cache(p["cache"])


def _state(p) -> dict:
    return json.loads(p["state"].read_text()) if p["state"].exists() else {}


def _save_state(p, state) -> None:
    p["state"].parent.mkdir(parents=True, exist_ok=True)
    p["state"].write_text(json.dumps(state, indent=1, sort_keys=True) + "\n")


def _gift(p, name, synthetic=False):
    return None if synthetic else gp.implied_gap_series(p["gaps"], name)


def _training_set(name, data, cfg, flows, through: pd.Timestamp | None, gift=None):
    X, y, _ = bt.dataset(name, data, cfg, flows, gift)
    if through is not None:
        keep = X.index <= through
        X, y = X[keep], y[keep]
    return X, y


# ----------------------------------------------------------------- commands

def cmd_fetch(args, cfg, p):
    data = download(start=cfg.start)
    save_cache(data, p["cache"])
    for k, v in data.items():
        last = v.index.max().date() if not v.empty else "none"
        print(f"{k:10s} {len(v):6d} rows, last {last}")


def cmd_backtest(args, cfg, p):
    data = _data(args, p)
    flows = None if args.synthetic else load_flows(p["flows"])
    gifts = {n: _gift(p, n, args.synthetic) for n in args.indices}
    summaries, preds = bt.run(data, cfg, args.indices, flows, gifts)
    text = bt.format_report(summaries, cfg)
    if args.synthetic:
        text = "> SYNTHETIC DATA: these numbers only test the code.\n\n" + text
    out = p["reports"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "backtest_summary.md").write_text(text + "\n")
    (out / "backtest_summary.json").write_text(json.dumps(
        {"config": cfg.to_dict(), "synthetic": bool(args.synthetic), "indices": summaries}, indent=1) + "\n")
    for name, df in preds.items():
        df.round(4).to_csv(out / f"backtest_predictions_{name}.csv", index_label="date")
    print(text)


def cmd_train(args, cfg, p):
    data = _data(args, p)
    state = _state(p)
    last = min(data[n].index.max() for n in args.indices)
    prev = state.get("trained_through")
    if prev and not args.force:
        age = (last - pd.Timestamp(prev)).days
        if age < cfg.retrain_every_days:
            print(f"Model trained through {prev}; {age} days old, under {cfg.retrain_every_days}. Not retraining.")
            return
    flows = None if args.synthetic else load_flows(p["flows"])
    info = {}
    for name in args.indices:
        X, y = _training_set(name, data, cfg, flows, last, _gift(p, name, args.synthetic))
        m = DirectionModel(cfg).fit(X, y)
        info[name] = {"rows": len(X), "calibrated": m.calibrated}
    state.update(trained_through=str(last.date()),
                 trained_at_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                 config=cfg.to_dict(), indices=info)
    _save_state(p, state)
    print(f"Model cut-off moved to {last.date()} ({', '.join(f'{k}: {v['rows']} days' for k, v in info.items())}).")


def _next_weekday(d: pd.Timestamp) -> pd.Timestamp:
    d = d + pd.Timedelta(days=1)
    while d.dayofweek >= 5:
        d += pd.Timedelta(days=1)
    return d


def cmd_predict(args, cfg, p):
    data = _data(args, p)
    flows = None if args.synthetic else load_flows(p["flows"])
    state = _state(p)
    if args.date:
        target = pd.Timestamp(args.date)
    else:
        now = datetime.now(IST)
        today = pd.Timestamp(now.date())
        last_close = max(data[n].index.max() for n in args.indices)
        if args.synthetic or today.dayofweek >= 5 or (now.hour, now.minute) >= (15, 30):
            # Weekend, after the close, or demo data: call the next weekday.
            target = _next_weekday(max(last_close, today) if not args.synthetic else last_close)
        else:
            target = today
    through = pd.Timestamp(state["trained_through"]) if state.get("trained_through") else None
    through = None if through is None else min(through, target - pd.Timedelta(days=1))
    calls, rows = [], []
    for name in args.indices:
        gift = _gift(p, name, args.synthetic)
        X, y = _training_set(name, data, cfg, flows,
                             through if through is not None else target - pd.Timedelta(days=1), gift)
        model = DirectionModel(cfg).fit(X, y)
        Xt = build_features(name, data, flows, next_day=target, gift=gift).loc[[target]]
        missing = [c for c in Xt.columns if pd.isna(Xt.iloc[0][c])]
        proba, conflict = apply_conflict_haircut(model.predict_proba(Xt), Xt, cfg)
        if bool(conflict.iloc[0]):
            missing = missing + [f"__conflict__ US {Xt.iloc[0]['spx_ret1']:+.1%}, Brent {Xt.iloc[0]['brent_ret1']:+.1%}"]
        call = to_call(proba, cfg.call_threshold).iloc[0]
        pr = proba.iloc[0]
        rec = {"trade_date": str(target.date()), "index": name, "call": call["call"],
               "top_class": call["top_class"], "top_prob": round(float(call["top_prob"]), 4),
               "p_DOWN": round(float(pr["DOWN"]), 4), "p_SIDEWAYS": round(float(pr["SIDEWAYS"]), 4),
               "p_UP": round(float(pr["UP"]), 4), "threshold": cfg.call_threshold,
               "band_pct": cfg.band_pct, "model": f"{cfg.model}/{cfg.calibration}",
               "model_trained_through": model.trained_through}
        calls.append(rec)
        rows.append((rec, missing))
    print(f"MarketPulse pre-open calls for {target.date()} (call shown only at "
          f"{cfg.call_threshold:.0%}+; sideways = within +/-{cfg.band_pct:.2f}% of previous close)")
    print(f"{'Index':10s} {'Call':26s} {'Top prob':>8s}   {'Down':>6s} {'Sideways':>8s} {'Up':>6s}")
    for rec, missing in rows:
        shown = rec["call"] if rec["call"] != NO_CALL else f"NO CALL (leans {rec['top_class']})"
        print(f"{rec['index']:10s} {shown:26s} {rec['top_prob']:8.1%}   {rec['p_DOWN']:6.1%} "
              f"{rec['p_SIDEWAYS']:8.1%} {rec['p_UP']:6.1%}")
        notes = [m for m in missing if m.startswith("__conflict__")]
        missing = [m for m in missing if not m.startswith("__conflict__")]
        for n in notes:
            print(f"   confidence cut {cfg.conflict_haircut:.0%}: US rallied but crude rose too "
                  f"({n.replace('__conflict__ ', '')}); this setup flipped the 18 Dec 2026 gap-up")
        if missing:
            print(f"   inputs not available yet (imputed): {', '.join(missing)}")
    print(DISCLAIMER)
    out = p["reports"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "latest_calls.json").write_text(json.dumps(
        {"trade_date": str(target.date()), "calls": calls, "disclaimer": DISCLAIMER}, indent=1) + "\n")
    if not args.no_log:
        sc.log_calls(p["scorecard"], calls)


def _print_scorecard(p):
    r = sc.report(p["scorecard"])
    if not r["calls_made"]:
        print(f"Scorecard: {r['settled_rows']} settled index-days, no 70%+ calls scored yet.")
    else:
        lo, hi = r["hit_rate_95ci"]
        print(f"Scorecard: {r['calls_made']} calls on {r['settled_rows']} settled index-days "
              f"({r['call_rate']:.0%} call rate); right {r['hits']} = {r['hit_rate']:.1%} "
              f"(95% range {lo:.0%} to {hi:.0%}).")
        for k, v in r["per_index"].items():
            print(f"  {k:10s} {v['hits']}/{v['calls']} = {v['hit_rate']:.0%}")
    if r["top_pick_accuracy_all_days"] is not None:
        print(f"Top pick on every day, including no-call days: {r['top_pick_accuracy_all_days']:.1%} right.")
    p["reports"].mkdir(parents=True, exist_ok=True)
    (p["reports"] / "scorecard_summary.json").write_text(json.dumps(r, indent=1, default=str) + "\n")
    return r


def cmd_postclose(args, cfg, p):
    data = _data(args, p)
    if p["gaps"].exists():
        gp.fill_actual_opens(p["gaps"], data)
    closes = {n: data[n]["Close"] for n in INDICES}
    df = sc.settle(p["scorecard"], closes)
    today = df[df["status"] == "settled"].tail(len(INDICES))
    for _, r in today.iterrows():
        verdict = "-" if r["call"] == NO_CALL else ("RIGHT" if str(r["hit"]) == "True" else "WRONG")
        print(f"{r['trade_date']} {r['index']:10s} call {r['call']:9s} actual {r['actual']:9s} "
              f"({float(r['actual_ret_pct']):+.2f}%) {verdict}")
    _print_scorecard(p)


def cmd_scorecard(args, cfg, p):
    _print_scorecard(p)
    if p["gaps"].exists():
        g = gp.summary(p["gaps"])
        if g["days"]:
            print(f"Gap log: GIFT Nifty's implied open pointed the wrong way on {g['reversals']} of {g['days']} "
                  f"logged days; average miss {g['mean_abs_miss_pts']} points.")


def cmd_gapcheck(args, cfg, p):
    if not args.date:
        sys.exit("gapcheck needs --date YYYY-MM-DD")
    row = gp.record(p["gaps"], trade_date=args.date, index=args.indices[0], prev_close=args.prev_close,
                    implied_open=args.implied_open, implied_gap_pts=args.implied_gap_pts,
                    actual_open=args.actual_open, actual_gap_pts=args.actual_gap_pts,
                    source=args.source, note=args.note)
    if args.refresh or (args.actual_open is None and args.actual_gap_pts is None and not args.synthetic):
        try:
            gp.fill_actual_opens(p["gaps"], _data(args, p))
            row = gp.load(p["gaps"]).set_index(["trade_date", "index"]).loc[(args.date, args.indices[0])].to_dict()
        except FileNotFoundError:
            pass
    ip, ap = row.get("implied_gap_pts"), row.get("actual_gap_pts")
    fmt = lambda v: "?" if v is None or pd.isna(v) else f"{float(v):+.0f}"
    verdict = {"True": "REVERSAL", "False": "same direction"}.get(str(row.get("reversal")), "open not known yet")
    print(f"{args.date} {args.indices[0]}: GIFT implied {fmt(ip)} pts, actual open {fmt(ap)} pts -> {verdict}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="marketpulse", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["fetch", "backtest", "train", "predict", "postclose", "scorecard",
                                        "gapcheck"])
    ap.add_argument("--root", default=str(PKG_ROOT), help="MarketPulse folder (default: this package's parent)")
    ap.add_argument("--cache", help="price cache folder (default: <root>/data/cache)")
    ap.add_argument("--flows", help="FII/DII CSV (default: <root>/data/fii_dii_flows.csv, optional)")
    ap.add_argument("--refresh", action="store_true", help="download fresh prices before running")
    ap.add_argument("--synthetic", action="store_true", help="use generated data (tests the code only)")
    ap.add_argument("--indices", nargs="+", default=list(INDICES), choices=list(INDICES))
    ap.add_argument("--date", help="predict: trade date YYYY-MM-DD (default: today IST)")
    ap.add_argument("--no-log", action="store_true", help="predict: do not write to the scorecard")
    ap.add_argument("--force", action="store_true", help="train: retrain even if the model is recent")
    for name, typ in (("prev_close", float), ("implied_open", float), ("implied_gap_pts", float),
                      ("actual_open", float), ("actual_gap_pts", float)):
        ap.add_argument(f"--{name.replace('_', '-')}", dest=name, type=typ, help="gapcheck")
    ap.add_argument("--source", help="gapcheck: where the numbers came from")
    ap.add_argument("--note", help="gapcheck: free text")
    for name, typ in (("conflict_haircut", float), ("conflict_us_min", float), ("conflict_crude_min", float)):
        ap.add_argument(f"--{name.replace('_', '-')}", dest=name, type=typ)
    for name, typ in (("band_mode", str), ("band_pct", float), ("band_k", float),
                      ("call_threshold", float), ("model", str), ("calibration", str),
                      ("refit_every", int), ("min_train_days", int), ("retrain_every_days", int),
                      ("start", str)):
        ap.add_argument(f"--{name.replace('_', '-')}", dest=name, type=typ)
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    cfg, p = _cfg(args), _paths(args)
    globals()[f"cmd_{args.command}"](args, cfg, p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
