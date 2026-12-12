"""Tests for the Isolation Forest detector."""

import numpy as np
import pandas as pd
import pytest

from cloudpulse.detectors.isolation_forest import (
    _robust_standardise,
    build_isolation_forest_report,
    causal_features,
    isolation_forest_scores,
)


def test_features_use_only_past_observations() -> None:
    group = pd.DataFrame({"value": [float(v) for v in range(30)]})
    original = causal_features(group, window=5, min_periods=5)

    changed = group.copy()
    changed.loc[20, "value"] = 1_000.0
    modified = causal_features(changed, window=5, min_periods=5)

    # Rows before the change are identical: no feature looks into the future.
    pd.testing.assert_frame_equal(original.iloc[:20], modified.iloc[:20])


def test_spike_scores_far_above_normal_points(synthetic_frame: pd.DataFrame) -> None:
    scores = isolation_forest_scores(synthetic_frame)
    ordered = synthetic_frame.reset_index(drop=True)
    labelled = scores[ordered["label"] == 1].dropna()
    normal = scores[ordered["label"] == 0].dropna()
    assert labelled.median() > normal.median() + 2


def test_scores_do_not_depend_on_labels(synthetic_frame: pd.DataFrame) -> None:
    flipped = synthetic_frame.copy()
    flipped["label"] = 1 - flipped["label"]
    pd.testing.assert_series_equal(
        isolation_forest_scores(synthetic_frame), isolation_forest_scores(flipped)
    )


def test_constant_reference_is_unscorable() -> None:
    assert _robust_standardise(np.array([1.0, 2.0]), np.array([0.5, 0.5, 0.5])) is None


def test_report_structure_and_validation(synthetic_frame: pd.DataFrame) -> None:
    report = build_isolation_forest_report(synthetic_frame)
    assert report["test_scoring_coverage"] > 0.9
    assert len(report["series"]) == 2
    assert report["test_micro_metrics"]["recall"] > 0.5

    with pytest.raises(ValueError):
        build_isolation_forest_report(synthetic_frame, threshold=-1)
    with pytest.raises(ValueError):
        build_isolation_forest_report(synthetic_frame.drop(columns="label"))
    with pytest.raises(ValueError):
        isolation_forest_scores(synthetic_frame, train_fraction=1.5)
