import json

import numpy as np
import pandas as pd
import pytest

from marketpulse import backtest as bt
from marketpulse import scorecard as sc
from marketpulse.cli import main
from marketpulse.config import CLASSES, DOWN, NO_CALL, SIDEWAYS, UP, Config
from marketpulse.features import build_features, label, labels
from marketpulse.model import DirectionModel, to_call
from marketpulse.synthetic import generate


@pytest.fixture(scope="module")
def data():
    return generate(n_days=1400, seed=3)


def test_label_band():
    assert label(0.0031, 0.003) == UP
    assert label(-0.0030, 0.003) == DOWN
    assert label(0.0029, 0.003) == SIDEWAYS
    assert label(np.nan, 0.003) is None


def test_labels_use_close_vs_previous_close(data):
    y = labels(data["NIFTY"], Config(band_pct=0.3))
    c = data["NIFTY"]["Close"]
    r = c.iloc[10] / c.iloc[9] - 1
    assert y.iloc[10] == label(r, 0.003)


def _perturb(data, after=None, on=None, cols=("Open", "High", "Low", "Close")):
    out = {k: v.copy() for k, v in data.items()}
    for k, v in out.items():
        m = v.index > after if after is not None else v.index == on
        for c in cols:
            v.loc[m, c] = v.loc[m, c] * 3.7
    return out


def test_no_lookahead_future_rows(data):
    """Changing anything after day T must not change features for days <= T."""
    T = data["NIFTY"].index[900]
    a = build_features("NIFTY", data)
    b = build_features("NIFTY", _perturb(data, after=T))
    pd.testing.assert_frame_equal(a.loc[:T], b.loc[:T])


def test_no_lookahead_same_day_close(data):
    """Day T's closes (any market) must not feed day T's pre-open features."""
    T = data["NIFTY"].index[900]
    a = build_features("NIFTY", data)
    b = build_features("NIFTY", _perturb(data, on=T, cols=("High", "Low", "Close")))
    pd.testing.assert_series_equal(a.loc[T], b.loc[T])


def test_asian_open_is_same_day(data):
    T = data["NIFTY"].index[900]
    a = build_features("NIFTY", data)
    b = build_features("NIFTY", _perturb(data, on=T, cols=("Open",)))
    assert a.loc[T, "nikkei_open_gap"] != b.loc[T, "nikkei_open_gap"]


def test_prediction_row_for_next_day(data):
    last = data["NIFTY"].index[-1]
    nxt = last + pd.offsets.BDay(1)
    X = build_features("NIFTY", data, next_day=nxt)
    assert X.index[-1] == nxt
    assert X.loc[nxt, "ret1"] == pytest.approx(data["NIFTY"]["Close"].pct_change().iloc[-1])


def test_probabilities_and_threshold(data):
    cfg = Config()
    X, y, _ = bt.dataset("NIFTY", data, cfg)
    m = DirectionModel(cfg).fit(X.iloc[:800], y.iloc[:800])
    p = m.predict_proba(X.iloc[800:900])
    assert list(p.columns) == CLASSES
    assert np.allclose(p.sum(axis=1), 1.0)
    calls = to_call(p, 0.7)
    low = calls["top_prob"] < 0.7
    assert (calls.loc[low, "call"] == NO_CALL).all()
    assert (calls.loc[~low, "call"] == calls.loc[~low, "top_class"]).all()


def test_walk_forward_only_trains_on_the_past(data, monkeypatch):
    cfg = Config(min_train_days=600, refit_every=50)
    X, y, _ = bt.dataset("NIFTY", data, cfg)
    seen = []
    orig = DirectionModel.fit

    def spy(self, Xtr, ytr):
        seen.append(Xtr.index.max())
        return orig(self, Xtr, ytr)

    monkeypatch.setattr(DirectionModel, "fit", spy)
    preds = bt.walk_forward(X, y, cfg)
    starts = [X.index[i] for i in range(cfg.min_train_days, len(X), cfg.refit_every)]
    assert all(t < s for t, s in zip(seen, starts))
    assert preds.index.min() == X.index[cfg.min_train_days]


def test_backtest_beats_baselines_on_planted_signal(data):
    cfg = Config(min_train_days=600, refit_every=20)
    s, _ = bt.run(data, cfg, ["NIFTY"])
    n = s["NIFTY"]
    assert n["model_accuracy_all_days"] > n["baseline_always_up"]
    t70 = next(b for b in n["by_threshold"] if b["threshold"] == 0.7)
    assert t70["calls"] > 0 and t70["hit_rate"] > 0.6


def test_wilson_interval():
    lo, hi = bt.wilson(70, 100)
    assert lo < 0.7 < hi and 0.6 < lo and hi < 0.8


def test_scorecard_log_settle_report(tmp_path):
    path = tmp_path / "calls.csv"
    base = {"threshold": 0.7, "band_pct": 0.3, "model": "logreg/sigmoid", "model_trained_through": "2026-12-11",
            "p_DOWN": 0.1, "p_SIDEWAYS": 0.15}
    sc.log_calls(path, [
        {**base, "trade_date": "2026-12-16", "index": "NIFTY", "call": UP, "top_class": UP, "top_prob": 0.75, "p_UP": 0.75},
        {**base, "trade_date": "2026-12-16", "index": "SENSEX", "call": NO_CALL, "top_class": UP, "top_prob": 0.55, "p_UP": 0.55},
        {**base, "trade_date": "2026-12-17", "index": "NIFTY", "call": DOWN, "top_class": DOWN, "top_prob": 0.72, "p_UP": 0.1},
    ])
    closes = {"NIFTY": pd.Series([100.0, 101.0], index=pd.to_datetime(["2026-12-15", "2026-12-16"])),
              "SENSEX": pd.Series([200.0, 200.2], index=pd.to_datetime(["2026-12-15", "2026-12-16"]))}
    df = sc.settle(path, closes)
    r = df.set_index(["trade_date", "index"])
    assert r.loc[("2026-12-16", "NIFTY"), "status"] == "settled"
    assert str(r.loc[("2026-12-16", "NIFTY"), "hit"]) == "True"
    assert r.loc[("2026-12-16", "SENSEX"), "actual"] == SIDEWAYS
    assert r.loc[("2026-12-17", "NIFTY"), "status"] == "open"  # close not in yet
    rep = sc.report(path)
    assert rep["calls_made"] == 1 and rep["hits"] == 1

    # Re-logging a settled day does not overwrite it.
    sc.log_calls(path, [{**base, "trade_date": "2026-12-16", "index": "NIFTY", "call": DOWN,
                         "top_class": DOWN, "top_prob": 0.9, "p_UP": 0.05}])
    assert sc.load(path).set_index(["trade_date", "index"]).loc[("2026-12-16", "NIFTY"), "call"] == UP


def test_scorecard_marks_holidays(tmp_path):
    path = tmp_path / "calls.csv"
    sc.log_calls(path, [{"trade_date": "2026-12-25", "index": "NIFTY", "call": UP, "top_class": UP,
                         "top_prob": 0.8, "band_pct": 0.3}])
    closes = {"NIFTY": pd.Series([1.0, 1.1], index=pd.to_datetime(["2026-12-24", "2026-12-28"]))}
    assert sc.settle(path, closes).iloc[0]["status"] == "no_session"


def test_cli_end_to_end_synthetic(tmp_path, capsys):
    root = str(tmp_path)
    assert main(["train", "--synthetic", "--root", root, "--indices", "NIFTY"]) == 0
    state = json.loads((tmp_path / "models" / "state.json").read_text())
    assert "trained_through" in state
    assert main(["predict", "--synthetic", "--root", root, "--indices", "NIFTY"]) == 0
    out = capsys.readouterr().out
    assert "NIFTY" in out and "not investment advice" in out
    calls = json.loads((tmp_path / "reports" / "latest_calls.json").read_text())["calls"]
    assert calls[0]["index"] == "NIFTY" and calls[0]["call"] in (UP, DOWN, SIDEWAYS, NO_CALL)
    assert (tmp_path / "scorecard" / "calls.csv").exists()
    # A second train inside the retrain window is skipped.
    assert main(["train", "--synthetic", "--root", root, "--indices", "NIFTY"]) == 0
    assert "Not retraining" in capsys.readouterr().out


# ------------------------------------------------- gap reversal (18 Dec 2026)

from marketpulse import gaps as gp
from marketpulse.model import apply_conflict_haircut, conflict_mask


def test_gap_log_points_only_reversal(tmp_path):
    path = tmp_path / "gaps.csv"
    row = gp.record(path, trade_date="2026-12-18", index="NIFTY", implied_gap_pts=59, actual_gap_pts=-66)
    assert row["reversal"] == "True" and row["miss_pts"] == -125
    assert gp.summary(path) == {"days": 1, "reversals": 1, "mean_abs_miss_pts": 125.0}


def test_gap_log_fills_actual_open_from_prices(tmp_path):
    path = tmp_path / "gaps.csv"
    gp.record(path, trade_date="2026-12-18", index="NIFTY", implied_open=25800.0)
    px = pd.DataFrame({"Open": [25690.0, 25634.0], "High": np.nan, "Low": np.nan, "Close": [25700.0, 25650.0]},
                      index=pd.to_datetime(["2026-12-17", "2026-12-18"]))
    df = gp.fill_actual_opens(path, {"NIFTY": px}).iloc[0]
    assert df["prev_close"] == 25700 and df["implied_gap_pts"] == 100 and df["actual_gap_pts"] == -66
    assert df["reversal"] == "True"
    s = gp.implied_gap_series(path, "NIFTY")
    assert s.loc["2026-12-18"] == pytest.approx(100 / 25700, rel=1e-4)


def test_gift_gap_is_same_day_feature(data):
    T = data["NIFTY"].index[900]
    gift = pd.Series([0.004], index=[T])
    X = build_features("NIFTY", data, gift=gift)
    assert X.loc[T, "gift_gap"] == pytest.approx(0.004)
    assert X["gift_gap"].notna().sum() == 1


def test_conflict_haircut_cuts_confidence():
    cfg = Config(conflict_haircut=0.5)
    X = pd.DataFrame({"spx_ret1": [0.032, 0.032, -0.01], "brent_ret1": [0.02, -0.01, 0.03]})
    proba = pd.DataFrame([[0.1, 0.1, 0.8]] * 3, columns=CLASSES)
    out, mask = apply_conflict_haircut(proba, X, cfg)
    assert list(mask) == [True, False, False]
    assert out.iloc[0]["UP"] < 0.7 < out.iloc[1]["UP"]          # the 80% call drops below 70%
    assert np.allclose(out.sum(axis=1), 1.0)
    assert to_call(out, 0.7).iloc[0]["call"] == NO_CALL
    assert not conflict_mask(X, Config(conflict_haircut=0)).empty
    off, _ = apply_conflict_haircut(proba, X, Config(conflict_haircut=0))
    pd.testing.assert_frame_equal(off, proba)


def test_backtest_reports_conflict_days(data):
    cfg = Config(min_train_days=600, refit_every=50, conflict_us_min=0.005, conflict_crude_min=0.005)
    s, preds = bt.run(data, cfg, ["NIFTY"])
    assert "us_crude_conflict" in preds["NIFTY"]
    assert s["NIFTY"]["us_crude_conflict_days"]["days"] > 0
