"""Configuration for MarketPulse direction calls.

Every setting can be overridden from the command line (see ``cli.py``).
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parent.parent  # .../MarketPulse

# Indices we make calls for (ledger name -> Yahoo Finance ticker).
INDICES = {
    "NIFTY": "^NSEI",
    "BANKNIFTY": "^NSEBANK",
    "SENSEX": "^BSESN",
}

# Series whose *last close strictly before* the Indian trading day is known
# by 9:10 AM IST. US closes land around 01:30-02:30 IST, Brent and USD/INR
# trade nearly round the clock, India VIX closes at 15:30 IST the day before.
GLOBAL_CLOSE = {
    "SPX": "^GSPC",
    "NASDAQ": "^IXIC",
    "BRENT": "BZ=F",
    "USDINR": "INR=X",
    "INDIAVIX": "^INDIAVIX",
}

# Asian markets that are already open by 9:10 AM IST on the same day.
# Only their *opening* price for that day is used (Nikkei opens 05:30 IST,
# Hang Seng 07:00 IST). Their close for that day is never used.
ASIA_OPEN = {
    "NIKKEI": "^N225",
    "HANGSENG": "^HSI",
}

UP, DOWN, SIDEWAYS, NO_CALL = "UP", "DOWN", "SIDEWAYS", "NO CALL"
CLASSES = [DOWN, SIDEWAYS, UP]


@dataclass
class Config:
    # Labelling. "fixed": |close/prev_close - 1| < band_pct% is SIDEWAYS.
    # "vol": the band is band_k x trailing 60-day stdev of daily returns.
    band_mode: str = "fixed"
    band_pct: float = 0.30
    band_k: float = 0.35

    # A call is shown only when the top calibrated probability >= this.
    call_threshold: float = 0.70

    # Model: "logreg" (default, regularised multinomial logistic regression)
    # or "gbm" (histogram gradient boosting).
    model: str = "logreg"
    # Probability calibration on a held-out, later slice of each training
    # window: "sigmoid" (Platt) or "isotonic".
    calibration: str = "sigmoid"
    calib_frac: float = 0.25

    # Walk-forward backtest.
    start: str = "2007-09-17"  # first full day of ^NSEI history on Yahoo
    min_train_days: int = 750  # about three years before the first test day
    refit_every: int = 5  # retrain every 5 trading days, like production
    train_window: int | None = None  # None = expanding window

    # Gap-reversal guard. When the US closed strongly up but Brent also rose
    # overnight (the 18 Dec 2026 setup: Nasdaq +4%, crude bouncing, Nifty
    # opened down instead of the gap-up GIFT Nifty implied), the call's
    # confidence is pulled toward "don't know" by conflict_haircut.
    conflict_us_min: float = 0.010      # S&P 500 previous-session return
    conflict_crude_min: float = 0.010   # Brent return over the same session
    conflict_haircut: float = 0.35      # 0 = off, 1 = all the way to 1/3 each

    # Production retraining: retrain when the saved model is older than this.
    retrain_every_days: int = 7

    def to_dict(self) -> dict:
        return asdict(self)
