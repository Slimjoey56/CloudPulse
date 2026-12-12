"""Shared fixtures: a small synthetic dataset in the Microsoft CSV layout."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest


def write_synthetic_dataset(root: Path, series: int = 2, points: int = 400, seed: int = 0) -> Path:
    """Write noisy series with injected spikes and a level shift, labelled as anomalies."""
    rng = np.random.default_rng(seed)
    for index in range(series):
        values = 100 + rng.normal(0, 2, points)
        labels = np.zeros(points, dtype=int)
        for spike in (int(points * 0.3), int(points * 0.7), int(points * 0.9)):
            values[spike] += 40
            labels[spike] = 1
        shift_start = int(points * 0.85)
        values[shift_start : shift_start + 5] += 25
        labels[shift_start : shift_start + 5] = 1

        timestamps = pd.date_range("2026-01-01", periods=points, freq="h")
        frame = pd.DataFrame(
            {
                "TimeStamp": timestamps.strftime("%Y-%m-%d %H:%M:%S"),
                "Value": values,
                "Label": labels,
            }
        )
        path = root / f"domain-{index}" / f"series-{index}.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(path, index=False)
    return root


@pytest.fixture()
def synthetic_data_dir(tmp_path: Path) -> Path:
    return write_synthetic_dataset(tmp_path / "data")


@pytest.fixture()
def synthetic_frame(synthetic_data_dir: Path) -> pd.DataFrame:
    from cloudpulse.data.microsoft import load_microsoft_series
    from cloudpulse.data.preparation import prepare_microsoft_model_frame

    frame, _ = prepare_microsoft_model_frame(load_microsoft_series(synthetic_data_dir))
    return frame
