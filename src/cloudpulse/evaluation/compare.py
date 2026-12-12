"""Side-by-side comparison of every detector under one evaluation protocol.

All detectors are scored on the same prepared frame and the same per-series
chronological 60/20/20 split, at the same predeclared threshold. Results include
point-level metrics (as in the individual detector reports) and event-level
metrics computed on the test partition only.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import pandas as pd

from cloudpulse.detectors.isolation_forest import isolation_forest_scores
from cloudpulse.detectors.robust import (
    DEFAULT_THRESHOLD,
    _micro_metrics,
    causal_rolling_scores,
    evaluate_precomputed_scores,
    static_robust_scores,
)
from cloudpulse.evaluation.events import event_metrics

logger = logging.getLogger(__name__)

TRAIN_FRACTION = 0.6
VALIDATION_FRACTION = 0.2


def test_partition_mask(
    frame: pd.DataFrame,
    train_fraction: float = TRAIN_FRACTION,
    validation_fraction: float = VALIDATION_FRACTION,
) -> pd.Series:
    """Boolean mask (aligned with ``frame.reset_index(drop=True)``) of test-partition rows."""
    ordered_frame = frame.reset_index(drop=True)
    mask = pd.Series(False, index=ordered_frame.index)
    for _, group in ordered_frame.groupby("series_id", sort=True):
        ordered = group.sort_values("timestamp", kind="stable")
        validation_end = int(len(ordered) * (train_fraction + validation_fraction))
        mask.loc[ordered.index[validation_end:]] = True
    return mask


def detector_scores(frame: pd.DataFrame) -> dict[str, pd.Series]:
    """Compute per-row scores for every detector, keyed by display name."""
    builders: dict[str, Callable[[pd.DataFrame], pd.Series]] = {
        "Static robust z-score": lambda f: static_robust_scores(f, TRAIN_FRACTION),
        "Causal rolling z-score": lambda f: causal_rolling_scores(f)["rolling_score"],
        "Isolation Forest": lambda f: isolation_forest_scores(f, TRAIN_FRACTION),
    }
    scores = {}
    for name, build in builders.items():
        logger.info("Scoring with %s", name)
        scores[name] = build(frame).reset_index(drop=True)
    return scores


def build_comparison_report(
    frame: pd.DataFrame,
    threshold: float = DEFAULT_THRESHOLD,
    scores: dict[str, pd.Series] | None = None,
) -> dict[str, Any]:
    """Point- and event-level test metrics for every detector."""
    scores = detector_scores(frame) if scores is None else scores
    ordered_frame = frame.reset_index(drop=True)
    is_test = test_partition_mask(ordered_frame)
    test_frame = ordered_frame.loc[is_test]

    detectors = {}
    for name, score in scores.items():
        evaluation = evaluate_precomputed_scores(
            ordered_frame, score, threshold, TRAIN_FRACTION, VALIDATION_FRACTION
        )
        fixed = evaluation["fixed_counts"]
        detectors[name] = {
            "test_scoring_coverage": fixed["scored_rows"] / fixed["test_rows"],
            "point_metrics": _micro_metrics(fixed),
            "validation_tuned_point_metrics": _micro_metrics(evaluation["tuned_counts"]),
            "event_metrics": event_metrics(test_frame, score.loc[is_test], threshold),
        }

    return {
        "threshold": float(threshold),
        "split": "per-series chronological 60/20/20; metrics on the final 20%",
        "event_definitions": (
            "Event = maximal run of labelled points. Detected = at least one alert inside "
            "the event. Delay = observations from event start to first alert. Alarm = "
            "maximal run of alerts. False alarm = alarm overlapping no event."
        ),
        "detectors": detectors,
    }


def comparison_markdown(report: dict[str, Any]) -> str:
    """Render the comparison as a Markdown table for documentation."""

    def pct(value: float | None) -> str:
        return "n/a" if value is None else f"{100 * value:.1f}%"

    lines = [
        "| Detector | Coverage | Precision | Recall | F1 | Event recall | "
        "Median delay (points) | False alarms per 1,000 points |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, result in report["detectors"].items():
        point, events = result["point_metrics"], result["event_metrics"]
        delay = events["median_detection_delay_points"]
        rate = events["false_alarms_per_1000_points"]
        lines.append(
            f"| {name} | {pct(result['test_scoring_coverage'])} | {pct(point['precision'])} | "
            f"{pct(point['recall'])} | {pct(point['f1'])} | {pct(events['event_recall'])} | "
            f"{'n/a' if delay is None else f'{delay:.0f}'} | "
            f"{'n/a' if rate is None else f'{rate:.1f}'} |"
        )
    return "\n".join(lines) + "\n"
