"""Calibrated evaluation: validation-chosen thresholds and a refit before testing.

The comparison in :mod:`cloudpulse.evaluation.compare` scores every detector at
one predeclared threshold (3.5) with models fitted on the training partition
only. Two things limit precision under that protocol:

* **One threshold does not suit every detector.** A z-score of 3.5 and an
  Isolation Forest score of 3.5 do not mean the same amount of evidence.
* **The reference period goes stale.** By the test period the training data is
  months old, so a lasting change in normal behaviour looks anomalous for weeks.

This module adds a second, two-stage protocol that mirrors how a detector would
be deployed. Neither stage touches test labels or test values:

1. **Calibrate.** Fit on the training partition, score the validation partition
   and choose one pooled threshold per detector that maximises validation F1.
2. **Refit and test.** Refit on all data before the test period (training plus
   validation, without labels), score the test period and alert at the
   threshold chosen in stage 1.

The causal rolling detector has no fitted reference, so stage 2 leaves its
scores unchanged; only its threshold is calibrated.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

from cloudpulse.detectors.isolation_forest import isolation_forest_scores
from cloudpulse.detectors.robust import (
    _micro_metrics,
    causal_rolling_scores,
    evaluate_precomputed_scores,
    static_robust_scores,
)
from cloudpulse.evaluation.compare import (
    TRAIN_FRACTION,
    VALIDATION_FRACTION,
    test_partition_mask,
)
from cloudpulse.evaluation.events import event_metrics

logger = logging.getLogger(__name__)

THRESHOLD_GRID: tuple[float, ...] = tuple(float(value) for value in np.arange(2.5, 10.01, 0.5))
REFIT_FRACTION = TRAIN_FRACTION + VALIDATION_FRACTION

ScoreBuilder = Callable[[pd.DataFrame, float], pd.Series]

# Each builder takes the fraction of every series used to fit the detector.
SCORE_BUILDERS: dict[str, ScoreBuilder] = {
    "Static robust z-score": static_robust_scores,
    "Causal rolling z-score": lambda frame, _fit_fraction: causal_rolling_scores(frame)[
        "rolling_score"
    ],
    "Isolation Forest": isolation_forest_scores,
}


def validation_partition_mask(
    frame: pd.DataFrame,
    train_fraction: float = TRAIN_FRACTION,
    validation_fraction: float = VALIDATION_FRACTION,
) -> pd.Series:
    """Boolean mask (aligned with ``frame.reset_index(drop=True)``) of validation rows."""
    ordered_frame = frame.reset_index(drop=True)
    mask = pd.Series(False, index=ordered_frame.index)
    for _, group in ordered_frame.groupby("series_id", sort=True):
        ordered = group.sort_values("timestamp", kind="stable")
        train_end = int(len(ordered) * train_fraction)
        validation_end = int(len(ordered) * (train_fraction + validation_fraction))
        mask.loc[ordered.index[train_end:validation_end]] = True
    return mask


def pooled_f1(labels: pd.Series, scores: pd.Series, threshold: float) -> float | None:
    """Micro F1 over scored rows, alerting where ``score >= threshold``."""
    scored = scores.notna()
    truth = labels.loc[scored].astype(bool).to_numpy()
    alerts = (scores.loc[scored] >= threshold).to_numpy()
    if not truth.any():
        return None
    true_positives = int((truth & alerts).sum())
    false_positives = int((~truth & alerts).sum())
    false_negatives = int((truth & ~alerts).sum())
    if true_positives == 0:
        return 0.0
    precision = true_positives / (true_positives + false_positives)
    recall = true_positives / (true_positives + false_negatives)
    return 2 * precision * recall / (precision + recall)


def select_pooled_threshold(
    frame: pd.DataFrame,
    scores: pd.Series,
    grid: tuple[float, ...] = THRESHOLD_GRID,
) -> tuple[float, float | None]:
    """Choose the grid threshold with the best pooled validation F1.

    Only validation rows are read, so test labels can never influence the
    choice. Ties go to the higher threshold, which raises fewer alerts.
    Returns ``(threshold, validation_f1)``.
    """
    if not grid:
        raise ValueError("grid must contain at least one threshold")
    ordered_frame = frame.reset_index(drop=True)
    aligned = pd.Series(scores).reset_index(drop=True)
    if len(aligned) != len(ordered_frame):
        raise ValueError("scores must have one value per frame row")

    is_validation = validation_partition_mask(ordered_frame)
    labels = ordered_frame.loc[is_validation, "label"]
    validation_scores = aligned.loc[is_validation]

    best_threshold, best_f1 = max(grid), None
    for candidate in sorted(grid):
        f1 = pooled_f1(labels, validation_scores, candidate)
        if f1 is None:
            continue
        if best_f1 is None or f1 >= best_f1:
            best_threshold, best_f1 = candidate, f1
    return float(best_threshold), best_f1


def build_calibrated_report(
    frame: pd.DataFrame,
    builders: dict[str, ScoreBuilder] | None = None,
    grid: tuple[float, ...] = THRESHOLD_GRID,
) -> dict[str, Any]:
    """Run the two-stage calibrated protocol for every detector."""
    builders = SCORE_BUILDERS if builders is None else builders
    ordered_frame = frame.reset_index(drop=True)
    is_test = test_partition_mask(ordered_frame)
    test_frame = ordered_frame.loc[is_test]

    detectors: dict[str, Any] = {}
    for name, build in builders.items():
        logger.info("Calibrating %s", name)
        calibration_scores = build(ordered_frame, TRAIN_FRACTION).reset_index(drop=True)
        threshold, validation_f1 = select_pooled_threshold(ordered_frame, calibration_scores, grid)

        logger.info("Refitting %s on all pre-test data", name)
        deployed_scores = build(ordered_frame, REFIT_FRACTION).reset_index(drop=True)
        evaluation = evaluate_precomputed_scores(
            ordered_frame, deployed_scores, threshold, TRAIN_FRACTION, VALIDATION_FRACTION
        )
        fixed = evaluation["fixed_counts"]
        detectors[name] = {
            "selected_threshold": threshold,
            "validation_f1_at_selected_threshold": validation_f1,
            "test_scoring_coverage": fixed["scored_rows"] / fixed["test_rows"],
            "point_metrics": _micro_metrics(fixed),
            "event_metrics": event_metrics(test_frame, deployed_scores.loc[is_test], threshold),
        }

    return {
        "protocol": (
            "Stage 1: fit on the first 60% of each series, score the next 20% and choose "
            "one pooled threshold per detector by validation F1. Stage 2: refit on the "
            "first 80% (no labels) and evaluate the final 20% at that threshold."
        ),
        "threshold_grid": list(grid),
        "refit_fraction": float(REFIT_FRACTION),
        "detectors": detectors,
    }


def calibrated_markdown(report: dict[str, Any]) -> str:
    """Render the calibrated results as a Markdown table."""

    def pct(value: float | None) -> str:
        return "n/a" if value is None else f"{100 * value:.1f}%"

    lines = [
        "| Detector | Threshold | Precision | Recall | F1 | Event recall | "
        "False alarms per 1,000 points |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, result in report["detectors"].items():
        point, events = result["point_metrics"], result["event_metrics"]
        rate = events["false_alarms_per_1000_points"]
        lines.append(
            f"| {name} | {result['selected_threshold']:.1f} | {pct(point['precision'])} | "
            f"{pct(point['recall'])} | {pct(point['f1'])} | {pct(events['event_recall'])} | "
            f"{'n/a' if rate is None else f'{rate:.1f}'} |"
        )
    return "\n".join(lines) + "\n"
