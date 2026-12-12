"""Robust z-score anomaly detectors and their chronological evaluation.

Two detectors are implemented:

* **Static robust z-score**: each series' median and robust scale are fitted on
  its training partition, and every later point is scored against them.
* **Causal rolling robust z-score**: each point is scored against the median and
  scale of the preceding window only, so the reference adapts to drift and no
  future information is used.

Both report per-series and pooled (micro-averaged) metrics on chronological
validation and test partitions, at a predeclared threshold and at a threshold
selected on validation data only.
"""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

KEY_COLUMNS = ["series_id", "timestamp"]
DEFAULT_THRESHOLD = 3.5


def chronological_split(
    frame: pd.DataFrame,
    train_fraction: float = 0.6,
    validation_fraction: float = 0.2,
) -> dict[str, pd.DataFrame]:
    """Split each series independently in timestamp order."""
    if not 0 < train_fraction < 1:
        raise ValueError("train_fraction must be between 0 and 1")
    if not 0 < validation_fraction < 1:
        raise ValueError("validation_fraction must be between 0 and 1")
    if train_fraction + validation_fraction >= 1:
        raise ValueError("train_fraction plus validation_fraction must be less than 1")
    if frame.duplicated(KEY_COLUMNS).any():
        raise ValueError("Chronological splitting requires unique series timestamps")

    parts: dict[str, list[pd.DataFrame]] = {
        "train": [],
        "validation": [],
        "test": [],
    }
    for _, group in frame.groupby("series_id", sort=True):
        ordered = group.sort_values("timestamp", kind="stable")
        row_count = len(ordered)
        train_end = int(row_count * train_fraction)
        validation_end = int(row_count * (train_fraction + validation_fraction))
        if train_end < 1 or validation_end <= train_end or validation_end >= row_count:
            raise ValueError(
                "Each series must contain enough rows for non-empty train, validation, "
                "and test splits"
            )
        parts["train"].append(ordered.iloc[:train_end])
        parts["validation"].append(ordered.iloc[train_end:validation_end])
        parts["test"].append(ordered.iloc[validation_end:])

    return {
        name: pd.concat(groups, ignore_index=True) if groups else frame.iloc[0:0].copy()
        for name, groups in parts.items()
    }


def _fit_robust_location_scale(values: pd.Series) -> tuple[float | None, float | None, str]:
    """Fit median and robust scale using training values only."""
    observed = values.dropna()
    if observed.empty:
        return None, None, "unavailable_no_training_values"

    center = float(observed.median())
    mad = float((observed - center).abs().median())
    if mad > 0:
        return center, 1.4826 * mad, "median_absolute_deviation"

    interquartile_range = float(observed.quantile(0.75) - observed.quantile(0.25))
    if interquartile_range > 0:
        return center, interquartile_range / 1.349, "interquartile_range_fallback"

    return center, None, "zero_variance_unscorable"


def _score_values(values: pd.Series, center: float, scale: float) -> pd.Series:
    """Calculate absolute robust z-scores using a positive training scale."""
    if scale <= 0 or not math.isfinite(scale):
        raise ValueError("scale must be finite and positive")
    return (values - center).abs() / scale


def _average_precision(labels: list[int], scores: list[float]) -> float | None:
    """Compute non-interpolated average precision, grouping tied scores."""
    positive_count = sum(labels)
    if positive_count == 0 or not labels:
        return None

    ordered = sorted(zip(scores, labels, strict=True), key=lambda pair: pair[0], reverse=True)
    true_positives = 0
    false_positives = 0
    previous_recall = 0.0
    average_precision = 0.0
    index = 0

    while index < len(ordered):
        current_score = ordered[index][0]
        while index < len(ordered) and ordered[index][0] == current_score:
            if ordered[index][1] == 1:
                true_positives += 1
            else:
                false_positives += 1
            index += 1
        recall = true_positives / positive_count
        precision = true_positives / (true_positives + false_positives)
        average_precision += (recall - previous_recall) * precision
        previous_recall = recall

    return float(average_precision)


def _evaluate_partition(
    frame: pd.DataFrame,
    center: float | None,
    scale: float | None,
    threshold: float,
) -> dict[str, Any]:
    """Evaluate one chronological partition; missing values are unscored."""
    observed = frame.loc[frame["value"].notna()].copy()
    missing_count = int(frame["value"].isna().sum())
    if center is None or scale is None or observed.empty:
        return {
            "rows": int(len(frame)),
            "scored_rows": 0,
            "unscored_rows": int(len(observed)),
            "unscored_positive_labels": int(observed["label"].sum()),
            "missing_value_rows": missing_count,
            "positive_labels": 0,
            "true_positives": 0,
            "false_positives": 0,
            "false_negatives": 0,
            "true_negatives": 0,
            "precision": 0.0,
            "recall": None,
            "f1": None,
            "average_precision": None,
        }

    scores = _score_values(observed["value"], center, scale).tolist()
    labels = observed["label"].astype(int).tolist()
    predictions = [int(score >= threshold) for score in scores]
    true_positives = sum(y == 1 and pred == 1 for y, pred in zip(labels, predictions, strict=True))
    false_positives = sum(y == 0 and pred == 1 for y, pred in zip(labels, predictions, strict=True))
    false_negatives = sum(y == 1 and pred == 0 for y, pred in zip(labels, predictions, strict=True))
    true_negatives = sum(y == 0 and pred == 0 for y, pred in zip(labels, predictions, strict=True))
    positive_count = sum(labels)
    precision = (
        true_positives / (true_positives + false_positives)
        if true_positives + false_positives
        else 0.0
    )
    recall = true_positives / positive_count if positive_count else None
    f1 = (
        2 * precision * recall / (precision + recall)
        if recall is not None and precision + recall
        else (0.0 if recall == 0 else None)
    )

    return {
        "rows": int(len(frame)),
        "scored_rows": int(len(observed)),
        "unscored_rows": 0,
        "unscored_positive_labels": 0,
        "missing_value_rows": missing_count,
        "positive_labels": int(positive_count),
        "true_positives": int(true_positives),
        "false_positives": int(false_positives),
        "false_negatives": int(false_negatives),
        "true_negatives": int(true_negatives),
        "precision": float(precision),
        "recall": float(recall) if recall is not None else None,
        "f1": float(f1) if f1 is not None else None,
        "average_precision": _average_precision(labels, scores),
    }


def _select_validation_threshold(
    frame: pd.DataFrame,
    center: float | None,
    scale: float | None,
    default_threshold: float,
) -> tuple[float, str]:
    """Select a threshold by validation F1 only; use the default when unscorable."""
    observed = frame.loc[frame["value"].notna()]
    if center is None or scale is None:
        return default_threshold, "fallback_unscorable_training_series"
    if observed.empty:
        return default_threshold, "fallback_no_scored_validation_rows"
    if not observed["label"].astype(int).any():
        return default_threshold, "fallback_no_validation_positives"

    candidates = (1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 6.0, 8.0, 10.0)
    best_threshold = default_threshold
    best_f1 = -1.0
    for candidate in candidates:
        metrics = _evaluate_partition(frame, center, scale, candidate)
        candidate_f1 = metrics["f1"]
        if candidate_f1 is None:
            continue
        if candidate_f1 > best_f1 or (
            math.isclose(candidate_f1, best_f1) and candidate > best_threshold
        ):
            best_f1 = candidate_f1
            best_threshold = candidate

    return best_threshold, "selected_max_validation_f1"


def _micro_metrics(counts: dict[str, int]) -> dict[str, Any]:
    """Calculate micro metrics, also counting unscored positives as misses."""
    true_positives = counts["true_positives"]
    false_positives = counts["false_positives"]
    false_negatives = counts["false_negatives"]
    precision = (
        true_positives / (true_positives + false_positives)
        if true_positives + false_positives
        else 0.0
    )
    recall = (
        true_positives / (true_positives + false_negatives)
        if true_positives + false_negatives
        else None
    )
    f1 = (
        2 * precision * recall / (precision + recall)
        if recall is not None and precision + recall
        else (0.0 if recall == 0 else None)
    )
    positive_count_with_unscored = (
        true_positives + false_negatives + counts["unscored_positive_labels"]
    )
    if positive_count_with_unscored:
        conservative_recall = true_positives / positive_count_with_unscored
    else:
        conservative_recall = None
    conservative_f1 = (
        2 * precision * conservative_recall / (precision + conservative_recall)
        if conservative_recall is not None and precision + conservative_recall
        else (0.0 if conservative_recall == 0 else None)
    )
    return {
        **counts,
        "precision": float(precision),
        "recall": float(recall) if recall is not None else None,
        "f1": float(f1) if f1 is not None else None,
        "recall_counting_unscored_as_misses": (
            float(conservative_recall) if conservative_recall is not None else None
        ),
        "f1_counting_unscored_as_misses": (
            float(conservative_f1) if conservative_f1 is not None else None
        ),
    }


def build_robust_zscore_report(
    frame: pd.DataFrame,
    threshold: float = DEFAULT_THRESHOLD,
    train_fraction: float = 0.6,
    validation_fraction: float = 0.2,
) -> dict[str, Any]:
    """Fit per-series robust statistics and compare fixed/tuned thresholds."""
    required = {"series_id", "timestamp", "value", "label"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")
    if threshold <= 0 or not math.isfinite(threshold):
        raise ValueError("threshold must be a finite positive number")

    splits = chronological_split(frame, train_fraction, validation_fraction)
    series_reports: list[dict[str, Any]] = []
    metric_keys = (
        "test_rows",
        "missing_value_rows",
        "scored_rows",
        "unscored_rows",
        "unscored_positive_labels",
        "positive_labels",
        "true_positives",
        "false_positives",
        "false_negatives",
        "true_negatives",
    )
    fixed_counts = {key: 0 for key in metric_keys}
    tuned_counts = {key: 0 for key in metric_keys}

    for series_id, train_group in splits["train"].groupby("series_id", sort=True):
        validation_group = splits["validation"].loc[splits["validation"]["series_id"] == series_id]
        test_group = splits["test"].loc[splits["test"]["series_id"] == series_id]
        center, scale, scale_method = _fit_robust_location_scale(train_group["value"])

        validation_fixed = _evaluate_partition(validation_group, center, scale, threshold)
        test_fixed = _evaluate_partition(test_group, center, scale, threshold)
        selected_threshold, selection_reason = _select_validation_threshold(
            validation_group, center, scale, threshold
        )
        validation_tuned = _evaluate_partition(validation_group, center, scale, selected_threshold)
        test_tuned = _evaluate_partition(test_group, center, scale, selected_threshold)

        for key in metric_keys:
            source_key = "rows" if key == "test_rows" else key
            fixed_counts[key] += int(test_fixed[source_key])
            tuned_counts[key] += int(test_tuned[source_key])

        series_reports.append(
            {
                "series_id": str(series_id),
                "train_rows": int(len(train_group)),
                "training_missing_value_rows": int(train_group["value"].isna().sum()),
                "training_center": center,
                "training_scale": scale,
                "scale_method": scale_method,
                "fixed_threshold": float(threshold),
                "validation": validation_fixed,
                "test": test_fixed,
                "validation_selected_threshold": float(selected_threshold),
                "threshold_selection": selection_reason,
                "validation_at_selected_threshold": validation_tuned,
                "test_at_validation_selected_threshold": test_tuned,
            }
        )

    scoring_coverage = (
        fixed_counts["scored_rows"] / fixed_counts["test_rows"]
        if fixed_counts["test_rows"]
        else 0.0
    )
    return {
        "method": "per-series training median and scaled MAD robust z-score",
        "threshold": float(threshold),
        "train_fraction": float(train_fraction),
        "validation_fraction": float(validation_fraction),
        "test_fraction": float(1 - train_fraction - validation_fraction),
        "threshold_tuning": (
            "Fixed-threshold results use the predeclared threshold. A second "
            "result selects each series' threshold by validation F1 from a "
            "predeclared grid; test labels are never used for selection."
        ),
        "validation_threshold_grid": [
            1.5,
            2.0,
            2.5,
            3.0,
            3.5,
            4.0,
            4.5,
            5.0,
            6.0,
            8.0,
            10.0,
        ],
        "fit_policy": (
            "Each series' median and robust scale are fitted using its training "
            "partition only. Labels are used only for validation threshold "
            "selection and evaluation."
        ),
        "missing_value_policy": "Rows with missing values are retained in splits but unscored.",
        "scale_fallbacks": {
            "primary": "1.4826 multiplied by training median absolute deviation",
            "secondary": "training interquartile range divided by 1.349",
            "zero_variance": "series is unscorable; no arbitrary anomaly flags are generated",
        },
        "test_scoring_coverage": float(scoring_coverage),
        "test_micro_metrics": _micro_metrics(fixed_counts),
        "validation_tuned_test_micro_metrics": _micro_metrics(tuned_counts),
        "series": series_reports,
    }


def static_robust_scores(frame: pd.DataFrame, train_fraction: float = 0.6) -> pd.Series:
    """Per-row static robust z-scores, aligned with ``frame.reset_index(drop=True)``.

    Each series is scored against the median and robust scale of its own
    training prefix. Rows in zero-variance series, or with missing values, get NaN.
    """
    result = pd.Series(float("nan"), index=range(len(frame)), dtype="float64")
    ordered_frame = frame.reset_index(drop=True)
    for _, group in ordered_frame.groupby("series_id", sort=True):
        ordered = group.sort_values("timestamp", kind="stable")
        train_end = int(len(ordered) * train_fraction)
        center, scale, _ = _fit_robust_location_scale(ordered["value"].iloc[:train_end])
        if center is not None and scale is not None:
            result.loc[ordered.index] = _score_values(ordered["value"], center, scale)
    return result


def _rolling_robust_scale(values: Any) -> float:
    """Estimate a positive robust scale from one historical window."""
    window = pd.Series(values, dtype="float64").dropna()
    if window.empty:
        return float("nan")
    center = float(window.median())
    mad = float((window - center).abs().median())
    if mad > 0:
        return 1.4826 * mad
    interquartile_range = float(window.quantile(0.75) - window.quantile(0.25))
    if interquartile_range > 0:
        return interquartile_range / 1.349
    return float("nan")


def causal_rolling_scores(
    frame: pd.DataFrame,
    window: int = 60,
    min_periods: int = 20,
    max_gap_factor: float = 3.0,
    reference_fraction: float = 0.6,
) -> pd.DataFrame:
    """Score each point from prior observations in its uninterrupted time segment.

    The current point is excluded with shift(1). Windows are observation-count
    based; a timestamp gap greater than max_gap_factor times the series'
    median positive sampling interval starts a fresh segment.
    """
    required = {"series_id", "timestamp", "value"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")
    if window < 2:
        raise ValueError("window must be at least 2")
    if min_periods < 2 or min_periods > window:
        raise ValueError("min_periods must be between 2 and window")
    if max_gap_factor <= 1 or not math.isfinite(max_gap_factor):
        raise ValueError("max_gap_factor must be finite and greater than 1")
    if not 0 < reference_fraction < 1:
        raise ValueError("reference_fraction must be between 0 and 1")
    if frame.duplicated(KEY_COLUMNS).any():
        raise ValueError("Rolling scoring requires unique series timestamps")

    result = frame.copy().reset_index(drop=True)
    result["_row_order"] = range(len(result))
    result["rolling_center"] = float("nan")
    result["rolling_scale"] = float("nan")
    result["rolling_score"] = float("nan")
    for _, group in result.groupby("series_id", sort=True):
        ordered = group.sort_values("timestamp", kind="stable")
        timestamps = pd.to_datetime(ordered["timestamp"], utc=True)
        intervals = timestamps.diff().dt.total_seconds()
        reference_end = max(2, int(len(ordered) * reference_fraction))
        positive_intervals = intervals.iloc[:reference_end].loc[intervals.iloc[:reference_end] > 0]
        segment_ids: pd.Series[Any]
        if positive_intervals.empty:
            segment_ids = pd.Series(0, index=ordered.index)
        else:
            typical_interval = float(positive_intervals.median())
            gap = intervals > typical_interval * max_gap_factor
            segment_ids = gap.fillna(False).cumsum()

        for _, segment in ordered.groupby(segment_ids, sort=False):
            historical = segment["value"].shift(1)
            center = historical.rolling(window=window, min_periods=min_periods).median()
            scale = historical.rolling(window=window, min_periods=min_periods).apply(
                _rolling_robust_scale, raw=True
            )
            score = (segment["value"] - center).abs() / scale
            result.loc[segment.index, "rolling_center"] = center
            result.loc[segment.index, "rolling_scale"] = scale
            result.loc[segment.index, "rolling_score"] = score

    return result.sort_values("_row_order").drop(columns="_row_order").reset_index(drop=True)


def _evaluate_rolling_partition(frame: pd.DataFrame, threshold: float) -> dict[str, Any]:
    """Evaluate rolling scores while separating missing and warm-up rows."""
    metrics = _evaluate_partition(frame, 0.0, 1.0, threshold)
    original_missing = int(frame["original_value"].isna().sum())
    warmup = frame["original_value"].notna() & frame["rolling_score"].isna()
    metrics["missing_value_rows"] = original_missing
    metrics["unscored_rows"] = int(warmup.sum())
    metrics["unscored_positive_labels"] = int(frame.loc[warmup, "label"].sum())
    return metrics


def build_causal_rolling_report(
    frame: pd.DataFrame,
    threshold: float = DEFAULT_THRESHOLD,
    window: int = 60,
    min_periods: int = 20,
    max_gap_factor: float = 3.0,
    train_fraction: float = 0.6,
    validation_fraction: float = 0.2,
) -> dict[str, Any]:
    """Evaluate causal rolling scores with validation-only threshold selection."""
    required = {"series_id", "timestamp", "value", "label"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(f"Missing required columns: {sorted(missing)}")
    if threshold <= 0 or not math.isfinite(threshold):
        raise ValueError("threshold must be a finite positive number")

    scored = causal_rolling_scores(frame, window, min_periods, max_gap_factor, train_fraction)
    evaluation = evaluate_precomputed_scores(
        frame, scored["rolling_score"], threshold, train_fraction, validation_fraction
    )
    fixed_counts = evaluation["fixed_counts"]
    tuned_counts = evaluation["tuned_counts"]
    series_reports = evaluation["series"]

    scoring_coverage = (
        fixed_counts["scored_rows"] / fixed_counts["test_rows"]
        if fixed_counts["test_rows"]
        else 0.0
    )
    return {
        "method": "causal per-series rolling median and scaled MAD robust z-score",
        "window_observations": int(window),
        "minimum_historical_observations": int(min_periods),
        "max_gap_factor": float(max_gap_factor),
        "threshold": float(threshold),
        "train_fraction": float(train_fraction),
        "validation_fraction": float(validation_fraction),
        "test_fraction": float(1 - train_fraction - validation_fraction),
        "causality_policy": (
            "Each score uses at most the preceding window observations; the current "
            "observation is excluded. Windows reset after gaps exceeding the configured "
            "multiple of the series median positive sampling interval estimated from "
            "the training prefix only."
        ),
        "missing_value_policy": (
            "Missing values remain in the time sequence and do not contribute to rolling "
            "statistics. A score is unavailable until the minimum number of historical "
            "non-missing observations is present."
        ),
        "scale_policy": (
            "Window scale uses 1.4826 times MAD; IQR divided by 1.349 is used when MAD "
            "is zero but IQR is positive. Zero-scale windows are unscorable."
        ),
        "validation_threshold_grid": [1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 6.0, 8.0, 10.0],
        "test_scoring_coverage": float(scoring_coverage),
        "test_micro_metrics": _micro_metrics(fixed_counts),
        "validation_tuned_test_micro_metrics": _micro_metrics(tuned_counts),
        "series": series_reports,
    }


METRIC_KEYS = (
    "test_rows",
    "missing_value_rows",
    "scored_rows",
    "unscored_rows",
    "unscored_positive_labels",
    "positive_labels",
    "true_positives",
    "false_positives",
    "false_negatives",
    "true_negatives",
)


def evaluate_precomputed_scores(
    frame: pd.DataFrame,
    scores: pd.Series,
    threshold: float = DEFAULT_THRESHOLD,
    train_fraction: float = 0.6,
    validation_fraction: float = 0.2,
) -> dict[str, Any]:
    """Evaluate any per-row anomaly score with the project's chronological protocol.

    ``scores`` must be aligned with ``frame`` (same row order) and NaN where a
    detector could not produce a score. This lets every detector - rolling
    z-score, Isolation Forest, or a future model - share identical splitting,
    threshold selection and metric code, so results are directly comparable.
    """
    if len(scores) != len(frame):
        raise ValueError("scores must have one value per frame row")

    splits = chronological_split(frame, train_fraction, validation_fraction)
    scored = frame.reset_index(drop=True).copy()
    scored["original_value"] = scored["value"]
    scored["value"] = pd.Series(scores).reset_index(drop=True)
    scored["rolling_score"] = scored["value"]
    series_reports: list[dict[str, Any]] = []
    fixed_counts = {key: 0 for key in METRIC_KEYS}
    tuned_counts = {key: 0 for key in METRIC_KEYS}

    for series_id, train_group in splits["train"].groupby("series_id", sort=True):
        series_rows = scored.loc[scored["series_id"] == series_id].copy()
        ordered = frame.loc[frame["series_id"] == series_id].sort_values("timestamp", kind="stable")
        train_end = int(len(ordered) * train_fraction)
        validation_end = int(len(ordered) * (train_fraction + validation_fraction))
        validation_times = set(ordered.iloc[train_end:validation_end]["timestamp"])
        test_times = set(ordered.iloc[validation_end:]["timestamp"])
        validation_group = series_rows.loc[series_rows["timestamp"].isin(validation_times)]
        test_group = series_rows.loc[series_rows["timestamp"].isin(test_times)]

        validation_fixed = _evaluate_rolling_partition(validation_group, threshold)
        test_fixed = _evaluate_rolling_partition(test_group, threshold)
        selected_threshold, selection_reason = _select_validation_threshold(
            validation_group, 0.0, 1.0, threshold
        )
        validation_tuned = _evaluate_rolling_partition(validation_group, selected_threshold)
        test_tuned = _evaluate_rolling_partition(test_group, selected_threshold)

        for key in METRIC_KEYS:
            source_key = "rows" if key == "test_rows" else key
            fixed_counts[key] += int(test_fixed[source_key])
            tuned_counts[key] += int(test_tuned[source_key])

        series_reports.append(
            {
                "series_id": str(series_id),
                "train_rows": int(len(train_group)),
                "rolling_warmup_or_gap_unscored_rows": int(
                    series_rows["rolling_score"].isna().sum()
                ),
                "fixed_threshold": float(threshold),
                "validation": validation_fixed,
                "test": test_fixed,
                "validation_selected_threshold": float(selected_threshold),
                "threshold_selection": selection_reason,
                "validation_at_selected_threshold": validation_tuned,
                "test_at_validation_selected_threshold": test_tuned,
            }
        )

    return {"fixed_counts": fixed_counts, "tuned_counts": tuned_counts, "series": series_reports}
