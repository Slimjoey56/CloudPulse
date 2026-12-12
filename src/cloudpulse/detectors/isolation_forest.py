"""Per-series Isolation Forest detector on causal window features.

Isolation Forest isolates points with random axis-aligned splits; anomalies need
fewer splits to isolate and therefore receive higher anomaly scores. It is an
unsupervised model, so labels are never used for fitting.

Design choices, fixed before evaluation:

* **Causal features only.** Every feature for time *t* uses the value at *t* and
  observations strictly before *t*:
    - ``value``: the raw measurement
    - ``delta``: change from the previous observation
    - ``deviation``: distance from the median of the preceding window
* **Fit on the training partition only**, separately for each series, because
  the series measure different quantities on different scales.
* **Comparable scores.** Raw Isolation Forest scores have no natural threshold,
  so each series' scores are standardised against the median and robust spread of
  its own *training* scores. The predeclared threshold of 3.5 then means
  "3.5 robust standard deviations more anomalous than typical training points",
  the same meaning it has for the z-score detectors.
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from cloudpulse.detectors.robust import (
    DEFAULT_THRESHOLD,
    _micro_metrics,
    evaluate_precomputed_scores,
)

FEATURE_COLUMNS = ["value", "delta", "deviation"]


def causal_features(group: pd.DataFrame, window: int = 60, min_periods: int = 20) -> pd.DataFrame:
    """Build the feature matrix for one series, ordered by timestamp.

    Rows without enough history (the first ``min_periods`` points) or with a
    missing value get NaN features and are left unscored.
    """
    values = group["value"]
    history = values.shift(1)  # strictly past observations
    rolling_median = history.rolling(window=window, min_periods=min_periods).median()
    return pd.DataFrame(
        {
            "value": values,
            "delta": values - history,
            "deviation": values - rolling_median,
        },
        index=group.index,
    )


def _robust_standardise(scores: np.ndarray, reference: np.ndarray) -> np.ndarray | None:
    """Standardise scores against the median and robust spread of reference scores."""
    center = float(np.median(reference))
    mad = float(np.median(np.abs(reference - center)))
    if mad > 0:
        scale = 1.4826 * mad
    else:
        q75, q25 = np.percentile(reference, [75, 25])
        if q75 - q25 <= 0:
            return None
        scale = float(q75 - q25) / 1.349
    standardised: np.ndarray = (scores - center) / scale
    return standardised  # constant training scores: the series is unscorable


def isolation_forest_scores(
    frame: pd.DataFrame,
    train_fraction: float = 0.6,
    window: int = 60,
    min_periods: int = 20,
    n_estimators: int = 200,
    random_state: int = 42,
) -> pd.Series:
    """Return standardised anomaly scores aligned with ``frame.reset_index(drop=True)``."""
    if not 0 < train_fraction < 1:
        raise ValueError("train_fraction must be between 0 and 1")

    ordered_frame = frame.reset_index(drop=True)
    result = pd.Series(np.nan, index=ordered_frame.index, dtype="float64")

    for _, group in ordered_frame.groupby("series_id", sort=True):
        ordered = group.sort_values("timestamp", kind="stable")
        features = causal_features(ordered, window, min_periods)
        complete = features.notna().all(axis=1)

        train_end = int(len(ordered) * train_fraction)
        is_train = pd.Series(False, index=ordered.index)
        is_train.iloc[:train_end] = True

        train_features = features.loc[is_train & complete]
        if len(train_features) < min_periods:
            continue  # not enough clean history to fit a model

        model = IsolationForest(n_estimators=n_estimators, random_state=random_state)
        model.fit(train_features.to_numpy())

        # score_samples is higher for normal points; negate so higher = more anomalous.
        all_scores = -model.score_samples(features.loc[complete].to_numpy())
        train_scores = -model.score_samples(train_features.to_numpy())
        standardised = _robust_standardise(all_scores, train_scores)
        if standardised is not None:
            result.loc[features.index[complete]] = standardised

    return result


def build_isolation_forest_report(
    frame: pd.DataFrame,
    threshold: float = DEFAULT_THRESHOLD,
    window: int = 60,
    min_periods: int = 20,
    n_estimators: int = 200,
    random_state: int = 42,
    train_fraction: float = 0.6,
    validation_fraction: float = 0.2,
) -> dict[str, Any]:
    """Evaluate the Isolation Forest with the same protocol as the z-score detectors."""
    required = {"series_id", "timestamp", "value", "label"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")
    if threshold <= 0 or not math.isfinite(threshold):
        raise ValueError("threshold must be a finite positive number")

    scores = isolation_forest_scores(
        frame, train_fraction, window, min_periods, n_estimators, random_state
    )
    evaluation = evaluate_precomputed_scores(
        frame, scores, threshold, train_fraction, validation_fraction
    )
    fixed, tuned = evaluation["fixed_counts"], evaluation["tuned_counts"]
    coverage = fixed["scored_rows"] / fixed["test_rows"] if fixed["test_rows"] else 0.0

    return {
        "method": "per-series Isolation Forest on causal window features",
        "features": FEATURE_COLUMNS,
        "window_observations": int(window),
        "minimum_historical_observations": int(min_periods),
        "n_estimators": int(n_estimators),
        "random_state": int(random_state),
        "threshold": float(threshold),
        "train_fraction": float(train_fraction),
        "validation_fraction": float(validation_fraction),
        "test_fraction": float(1 - train_fraction - validation_fraction),
        "fit_policy": (
            "One model per series, fitted on complete training-partition feature rows "
            "only. Labels are never used for fitting."
        ),
        "score_policy": (
            "Negated score_samples, robustly standardised against each series' training "
            "scores (median and 1.4826 x MAD, IQR fallback)."
        ),
        "test_scoring_coverage": float(coverage),
        "test_micro_metrics": _micro_metrics(fixed),
        "validation_tuned_test_micro_metrics": _micro_metrics(tuned),
        "series": evaluation["series"],
    }
