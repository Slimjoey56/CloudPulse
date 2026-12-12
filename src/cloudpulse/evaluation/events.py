"""Event-level evaluation of anomaly alerts.

Point-level metrics treat every labelled timestamp as a separate target. An
operator, however, cares about *incidents*: was each anomalous episode noticed,
how quickly, and how many false alarms were raised? This module groups
consecutive labelled points into events and consecutive alerts into alarms.

Definitions (applied per series, in timestamp order):

* **Event**: a maximal run of consecutive points labelled anomalous.
* **Detected event**: at least one alert falls inside the event.
* **Detection delay**: observations from the event's first point to its first alert
  (0 means the very first anomalous point was flagged).
* **Alarm**: a maximal run of consecutive alerts.
* **False alarm**: an alarm that overlaps no labelled event.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Return (start, end) index pairs, end exclusive, for each run of True values."""
    if not mask.any():
        return []
    padded = np.concatenate([[False], mask, [False]]).astype(int)
    changes = np.diff(padded)
    starts = np.flatnonzero(changes == 1)
    ends = np.flatnonzero(changes == -1)
    return list(zip(starts.tolist(), ends.tolist(), strict=True))


def series_event_metrics(labels: np.ndarray, alerts: np.ndarray) -> dict[str, Any]:
    """Event metrics for a single series. Both arrays must be in timestamp order."""
    labels = np.asarray(labels, dtype=bool)
    alerts = np.asarray(alerts, dtype=bool)
    if labels.shape != alerts.shape:
        raise ValueError("labels and alerts must have the same length")

    events = _runs(labels)
    alarms = _runs(alerts)

    delays: list[int] = []
    for start, end in events:
        hits = np.flatnonzero(alerts[start:end])
        if hits.size:
            delays.append(int(hits[0]))

    false_alarms = sum(1 for start, end in alarms if not labels[start:end].any())
    return {
        "points": int(labels.size),
        "events": len(events),
        "detected_events": len(delays),
        "delays": delays,
        "alarms": len(alarms),
        "false_alarms": int(false_alarms),
    }


def aggregate_event_metrics(per_series: list[dict[str, Any]]) -> dict[str, Any]:
    """Pool per-series event metrics into one summary."""
    points = sum(item["points"] for item in per_series)
    events = sum(item["events"] for item in per_series)
    detected = sum(item["detected_events"] for item in per_series)
    alarms = sum(item["alarms"] for item in per_series)
    false_alarms = sum(item["false_alarms"] for item in per_series)
    delays = [delay for item in per_series for delay in item["delays"]]

    return {
        "test_points": int(points),
        "events": int(events),
        "detected_events": int(detected),
        "event_recall": detected / events if events else None,
        "median_detection_delay_points": float(np.median(delays)) if delays else None,
        "mean_detection_delay_points": float(np.mean(delays)) if delays else None,
        "alarms": int(alarms),
        "false_alarms": int(false_alarms),
        "alarm_precision": (alarms - false_alarms) / alarms if alarms else None,
        "false_alarms_per_1000_points": 1000 * false_alarms / points if points else None,
    }


def event_metrics(
    frame: pd.DataFrame,
    scores: pd.Series,
    threshold: float,
) -> dict[str, Any]:
    """Event metrics for all series in ``frame``, alerting where score >= threshold.

    ``scores`` must be aligned with ``frame.reset_index(drop=True)``. Unscored rows
    (NaN) never raise an alert but still count as points, and their labels still
    form part of events, so a detector cannot look better by declining to score.
    """
    ordered_frame = frame.reset_index(drop=True)
    alerts_all = (pd.Series(scores).reset_index(drop=True) >= threshold).fillna(False)

    per_series = []
    for _, group in ordered_frame.groupby("series_id", sort=True):
        ordered = group.sort_values("timestamp", kind="stable")
        per_series.append(
            series_event_metrics(
                ordered["label"].astype(bool).to_numpy(),
                alerts_all.loc[ordered.index].to_numpy(dtype=bool),
            )
        )
    return aggregate_event_metrics(per_series)
