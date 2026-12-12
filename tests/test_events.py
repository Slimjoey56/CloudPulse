"""Tests for event-level alert evaluation."""

import numpy as np
import pandas as pd
import pytest

from cloudpulse.evaluation.events import (
    aggregate_event_metrics,
    event_metrics,
    series_event_metrics,
)


def test_detected_event_delay_and_false_alarm() -> None:
    labels = np.array([0, 1, 1, 1, 0, 0, 0, 0, 0, 0])
    alerts = np.array([0, 0, 1, 0, 0, 0, 1, 1, 0, 0])
    result = series_event_metrics(labels, alerts)

    assert result["events"] == 1
    assert result["detected_events"] == 1
    assert result["delays"] == [1]  # first alert is one point after the event starts
    assert result["alarms"] == 2
    assert result["false_alarms"] == 1  # the alarm at positions 6-7 overlaps no event


def test_missed_event_has_no_delay() -> None:
    result = series_event_metrics(np.array([0, 1, 1, 0]), np.array([0, 0, 0, 0]))
    assert result["detected_events"] == 0
    assert result["delays"] == []


def test_mismatched_lengths_are_rejected() -> None:
    with pytest.raises(ValueError):
        series_event_metrics(np.array([0, 1]), np.array([1]))


def test_aggregate_pools_series_and_handles_no_events() -> None:
    pooled = aggregate_event_metrics(
        [
            series_event_metrics(np.array([1, 1, 0, 0]), np.array([1, 0, 0, 1])),
            series_event_metrics(np.array([0, 0, 0, 0]), np.array([0, 0, 0, 0])),
        ]
    )
    assert pooled["events"] == 1
    assert pooled["event_recall"] == 1.0
    assert pooled["false_alarms"] == 1
    assert pooled["false_alarms_per_1000_points"] == pytest.approx(1000 / 8)

    empty = aggregate_event_metrics([series_event_metrics(np.zeros(3), np.zeros(3))])
    assert empty["event_recall"] is None
    assert empty["median_detection_delay_points"] is None


def test_unscored_rows_never_alert() -> None:
    frame = pd.DataFrame(
        {
            "series_id": ["a"] * 4,
            "timestamp": pd.date_range("2026-01-01", periods=4, freq="h", tz="UTC"),
            "label": [0, 1, 1, 0],
        }
    )
    scores = pd.Series([np.nan, np.nan, np.nan, np.nan])
    result = event_metrics(frame, scores, threshold=3.5)
    assert result["events"] == 1
    assert result["detected_events"] == 0
    assert result["alarms"] == 0
