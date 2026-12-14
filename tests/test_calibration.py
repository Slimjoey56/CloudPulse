"""Tests for the calibrated protocol: validation thresholds and the pre-test refit."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from cloudpulse import cli
from cloudpulse.evaluation.calibration import (
    REFIT_FRACTION,
    build_calibrated_report,
    calibrated_markdown,
    pooled_f1,
    select_pooled_threshold,
    validation_partition_mask,
)
from cloudpulse.evaluation.compare import test_partition_mask as final_period_mask


def test_validation_mask_is_the_middle_twenty_percent(synthetic_frame: pd.DataFrame) -> None:
    validation = validation_partition_mask(synthetic_frame)
    test = final_period_mask(synthetic_frame)
    assert not (validation & test).any()
    for _, group in synthetic_frame.reset_index(drop=True).groupby("series_id"):
        assert validation.loc[group.index].sum() == int(len(group) * 0.8) - int(len(group) * 0.6)


def test_pooled_f1_counts_only_scored_rows() -> None:
    labels = pd.Series([1, 0, 1, 0])
    scores = pd.Series([9.0, 9.0, np.nan, 1.0])
    # Scored rows: one true positive, one false positive, no false negative.
    assert pooled_f1(labels, scores, 5.0) == pytest.approx(2 / 3)
    assert pooled_f1(pd.Series([0, 0]), pd.Series([9.0, 1.0]), 5.0) is None
    assert pooled_f1(pd.Series([1, 0]), pd.Series([1.0, 9.0]), 5.0) == 0.0


def test_threshold_choice_ignores_test_labels(synthetic_frame: pd.DataFrame) -> None:
    frame = synthetic_frame.reset_index(drop=True)
    scores = pd.Series(np.where(frame["label"] == 1, 7.0, 1.0))
    chosen, f1 = select_pooled_threshold(frame, scores)
    assert chosen == 7.0  # highest threshold that still catches every validation anomaly
    assert f1 == pytest.approx(1.0)

    # Rewriting every test-period label must not move the chosen threshold.
    tampered = frame.copy()
    is_test = final_period_mask(tampered)
    tampered.loc[is_test, "label"] = 1 - tampered.loc[is_test, "label"]
    assert select_pooled_threshold(tampered, scores) == (chosen, f1)


def test_threshold_selection_rejects_bad_input(synthetic_frame: pd.DataFrame) -> None:
    scores = pd.Series(1.0, index=range(len(synthetic_frame)))
    with pytest.raises(ValueError):
        select_pooled_threshold(synthetic_frame, scores, grid=())
    with pytest.raises(ValueError):
        select_pooled_threshold(synthetic_frame, scores.iloc[:-1])


def test_refit_uses_pre_test_data_only(synthetic_frame: pd.DataFrame) -> None:
    calls: list[float] = []

    def recording_builder(frame: pd.DataFrame, fit_fraction: float) -> pd.Series:
        calls.append(fit_fraction)
        return pd.Series(np.where(frame["label"] == 1, 9.0, 0.0))

    report = build_calibrated_report(synthetic_frame, {"Oracle": recording_builder})
    assert calls == [0.6, REFIT_FRACTION]
    result = report["detectors"]["Oracle"]
    assert result["point_metrics"]["precision"] == 1.0
    assert result["event_metrics"]["false_alarms"] == 0


def test_calibrated_report_covers_every_detector(synthetic_frame: pd.DataFrame) -> None:
    report = build_calibrated_report(synthetic_frame)
    assert set(report["detectors"]) == {
        "Static robust z-score",
        "Causal rolling z-score",
        "Isolation Forest",
    }
    for result in report["detectors"].values():
        assert result["selected_threshold"] in report["threshold_grid"]
    assert calibrated_markdown(report).count("\n") == 5


def test_cli_calibrate_writes_reports(synthetic_data_dir: Path, tmp_path: Path) -> None:
    output = tmp_path / "calibrated.json"
    assert (
        cli.main(["-q", "calibrate", "--data", str(synthetic_data_dir), "--output", str(output)])
        == 0
    )
    assert output.exists()
    assert output.with_suffix(".md").exists()
