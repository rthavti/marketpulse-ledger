"""Calibrated three-way classifier (DOWN / SIDEWAYS / UP)."""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.frozen import FrozenEstimator
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .config import CLASSES, NO_CALL, Config


def make_base(cfg: Config):
    if cfg.model == "logreg":
        # Strong L2 regularisation (C=0.05); scikit-learn 1.10+ spells it alpha=1/C.
        reg = {"alpha": 20.0} if "alpha" in LogisticRegression().get_params() else {"C": 0.05}
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                             LogisticRegression(max_iter=2000, **reg))
    if cfg.model == "gbm":
        return HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=150,
                                              min_samples_leaf=40, l2_regularization=1.0,
                                              random_state=0)
    raise ValueError(f"unknown model {cfg.model!r}")


class DirectionModel:
    """Base model fitted on the earlier part of the training window, then
    calibrated on the later part, so probabilities reflect out-of-sample
    behaviour rather than in-sample fit."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.model = None
        self.features: list[str] = []
        self.trained_through: str | None = None
        self.trained_at: str | None = None
        self.calibrated = False

    def fit(self, X: pd.DataFrame, y: pd.Series) -> "DirectionModel":
        self.features = list(X.columns)
        n = len(X)
        n_cal = int(n * self.cfg.calib_frac)
        Xb, yb = X.iloc[: n - n_cal], y.iloc[: n - n_cal]
        Xc, yc = X.iloc[n - n_cal:], y.iloc[n - n_cal:]
        base = make_base(self.cfg).fit(Xb, yb)
        if n_cal >= 60 and set(yc.unique()) >= set(base.classes_):
            cal = CalibratedClassifierCV(FrozenEstimator(base), method=self.cfg.calibration)
            self.model = cal.fit(Xc, yc)
            self.calibrated = True
        else:
            self.model = make_base(self.cfg).fit(X, y)
            self.calibrated = False
        self.trained_through = str(pd.Timestamp(X.index.max()).date())
        self.trained_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return self

    def predict_proba(self, X: pd.DataFrame) -> pd.DataFrame:
        X = X.reindex(columns=self.features)
        p = self.model.predict_proba(X)
        out = pd.DataFrame(0.0, index=X.index, columns=CLASSES)
        for j, cls in enumerate(self.model.classes_):
            out[cls] = p[:, j]
        return out.div(out.sum(axis=1), axis=0)



def to_call(proba: pd.DataFrame, threshold: float) -> pd.DataFrame:
    """Turn probabilities into a call, or NO CALL below the threshold."""
    top = proba.idxmax(axis=1)
    top_p = proba.max(axis=1)
    call = np.where(top_p >= threshold, top, NO_CALL)
    return pd.DataFrame({"top_class": top, "top_prob": top_p, "call": call}, index=proba.index)
