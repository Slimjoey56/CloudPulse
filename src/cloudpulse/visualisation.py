"""Figures for the README and research documentation.

Requires the optional ``viz`` extra (``pip install -e ".[viz]"``). Every figure is
rendered from the real dataset by ``cloudpulse figures``, so the documentation can
always be regenerated from source.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # render to files; no display needed (CI, servers)
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from cloudpulse.detectors.robust import DEFAULT_THRESHOLD  # noqa: E402
from cloudpulse.evaluation.compare import (  # noqa: E402
    build_comparison_report,
    detector_scores,
    test_partition_mask,
)

COLOURS = {
    "Static robust z-score": "#4C72B0",
    "Causal rolling z-score": "#DD8452",
    "Isolation Forest": "#55A868",
}


def plot_detector_comparison(report: dict, path: Path) -> Path:
    """Grouped bar chart of point- and event-level test metrics for each detector."""
    metrics = {
        "Precision": lambda d: d["point_metrics"]["precision"],
        "Recall": lambda d: d["point_metrics"]["recall"],
        "F1": lambda d: d["point_metrics"]["f1"],
        "Event recall": lambda d: d["event_metrics"]["event_recall"],
        "Alarm precision": lambda d: d["event_metrics"]["alarm_precision"],
    }
    detectors = report["detectors"]
    width = 0.8 / len(detectors)

    fig, ax = plt.subplots(figsize=(10, 4.5))
    for offset, (name, result) in enumerate(detectors.items()):
        values = [getter(result) or 0.0 for getter in metrics.values()]
        positions = [i + (offset - (len(detectors) - 1) / 2) * width for i in range(len(metrics))]
        bars = ax.bar(positions, values, width, label=name, color=COLOURS.get(name))
        ax.bar_label(bars, labels=[f"{v:.0%}" for v in values], fontsize=7, padding=2)

    ax.set_xticks(range(len(metrics)), list(metrics))
    ax.set_ylim(0, 1.1)
    ax.yaxis.set_major_formatter(lambda value, _: f"{value:.0%}")
    ax.set_title(f"Test-set performance at threshold {report['threshold']}")
    ax.legend(frameon=False, ncols=3, loc="upper center", bbox_to_anchor=(0.5, -0.08))
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def choose_example_series(frame: pd.DataFrame) -> str:
    """Pick the series with the most labelled anomalies in its test partition."""
    is_test = test_partition_mask(frame)
    test = frame.reset_index(drop=True).loc[is_test]
    return str(test.groupby("series_id")["label"].sum().idxmax())


def plot_series_alerts(
    frame: pd.DataFrame,
    scores: dict[str, pd.Series],
    series_id: str,
    path: Path,
    threshold: float = DEFAULT_THRESHOLD,
) -> Path:
    """Test-period telemetry for one series, with labelled anomalies and each detector's alerts."""
    ordered_frame = frame.reset_index(drop=True)
    is_test = test_partition_mask(ordered_frame)
    rows = ordered_frame.loc[is_test & (ordered_frame["series_id"] == series_id)].sort_values(
        "timestamp"
    )

    fig, axes = plt.subplots(
        len(scores) + 1,
        1,
        figsize=(11, 2 + 1.1 * len(scores)),
        sharex=True,
        gridspec_kw={"height_ratios": [3] + [0.6] * len(scores)},
    )
    value_ax = axes[0]
    value_ax.plot(rows["timestamp"], rows["value"], color="#333333", linewidth=0.8)
    anomalies = rows.loc[rows["label"].astype(bool)]
    value_ax.scatter(
        anomalies["timestamp"],
        anomalies["value"],
        color="crimson",
        s=14,
        zorder=3,
        label="labelled anomaly",
    )
    value_ax.set_title(f"Series '{series_id}': test period")
    value_ax.set_ylabel("value")
    value_ax.legend(frameon=False, loc="upper left")

    # One strip per detector, with a tick wherever it raised an alert.
    for ax, (name, score) in zip(axes[1:], scores.items(), strict=True):
        alerts = rows.loc[score.loc[rows.index] >= threshold, "timestamp"]
        ax.vlines(alerts, 0, 1, color=COLOURS.get(name), linewidth=0.8)
        ax.set_yticks([])
        ax.set_ylabel(name, rotation=0, ha="right", va="center", fontsize=8)
        ax.set_ylim(0, 1)

    for ax in axes:
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def render_all_figures(frame: pd.DataFrame, output_dir: Path) -> list[Path]:
    """Render every documentation figure into ``output_dir``."""
    output_dir.mkdir(parents=True, exist_ok=True)
    scores = detector_scores(frame)
    report = build_comparison_report(frame, scores=scores)
    series_id = choose_example_series(frame)
    return [
        plot_detector_comparison(report, output_dir / "detector_comparison.png"),
        plot_series_alerts(frame, scores, series_id, output_dir / "example_series_alerts.png"),
    ]
