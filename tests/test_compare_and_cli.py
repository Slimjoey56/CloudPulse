"""End-to-end tests for the comparison, figures and command-line interface."""

import io
import json
import zipfile
from pathlib import Path
from unittest import mock

import pandas as pd
import pytest

from cloudpulse import cli
from cloudpulse.detectors.robust import (
    build_causal_rolling_report,
    causal_rolling_scores,
    evaluate_precomputed_scores,
)
from cloudpulse.evaluation.compare import build_comparison_report, comparison_markdown


def test_precomputed_evaluation_reproduces_rolling_report(synthetic_frame: pd.DataFrame) -> None:
    # The generic evaluator must give exactly the same counts as the dedicated report.
    report = build_causal_rolling_report(synthetic_frame)
    scores = causal_rolling_scores(synthetic_frame)["rolling_score"]
    generic = evaluate_precomputed_scores(synthetic_frame, scores)
    assert (
        report["test_micro_metrics"]["true_positives"] == generic["fixed_counts"]["true_positives"]
    )
    assert (
        report["test_micro_metrics"]["false_positives"]
        == generic["fixed_counts"]["false_positives"]
    )

    with pytest.raises(ValueError):
        evaluate_precomputed_scores(synthetic_frame, scores.iloc[:-1])


def test_comparison_covers_every_detector(synthetic_frame: pd.DataFrame) -> None:
    report = build_comparison_report(synthetic_frame)
    assert set(report["detectors"]) == {
        "Static robust z-score",
        "Causal rolling z-score",
        "Isolation Forest",
    }
    table = comparison_markdown(report)
    assert table.count("\n") == 5  # header, separator and one row per detector


def test_cli_runs_full_pipeline(synthetic_data_dir: Path, tmp_path: Path) -> None:
    out = tmp_path / "reports"
    assert (
        cli.main(
            ["-q", "audit", "--data", str(synthetic_data_dir), "--output", str(out / "audit.json")]
        )
        == 0
    )
    assert (
        cli.main(
            [
                "-q",
                "explore",
                "--data",
                str(synthetic_data_dir),
                "--output",
                str(out / "explore.json"),
            ]
        )
        == 0
    )
    assert (
        cli.main(
            [
                "-q",
                "evaluate",
                "--data",
                str(synthetic_data_dir),
                "--output",
                str(out / "static.json"),
                "--rolling-output",
                str(out / "rolling.json"),
            ]
        )
        == 0
    )
    assert (
        cli.main(
            [
                "-q",
                "compare",
                "--data",
                str(synthetic_data_dir),
                "--output",
                str(out / "compare.json"),
                "--isolation-forest-output",
                str(out / "iforest.json"),
            ]
        )
        == 0
    )
    for name in ("audit", "explore", "static", "rolling", "compare", "iforest"):
        assert json.loads((out / f"{name}.json").read_text())
    assert (out / "compare.md").read_text().startswith("| Detector")


def test_cli_renders_figures(synthetic_data_dir: Path, tmp_path: Path) -> None:
    figures = tmp_path / "figures"
    assert (
        cli.main(["-q", "figures", "--data", str(synthetic_data_dir), "--output-dir", str(figures)])
        == 0
    )
    assert (figures / "detector_comparison.png").stat().st_size > 10_000
    assert (figures / "example_series_alerts.png").stat().st_size > 10_000


def test_cli_requires_a_command() -> None:
    with pytest.raises(SystemExit):
        cli.main([])


def _fake_archive(csv_count: int) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("repo-abc/README.md", "ignored")
        for index in range(csv_count):
            archive.writestr(f"repo-abc/data/domain/s{index}.csv", "TimeStamp,Value,Label\n")
            archive.writestr(f"repo-abc/data/domain/s{index}.csv-metadata.json", "{}")
    return buffer.getvalue()


class _FakeResponse(io.BytesIO):
    def __enter__(self):  # type: ignore[no-untyped-def]
        return self

    def __exit__(self, *args: object) -> None:
        self.close()


def test_download_extracts_and_records_provenance(tmp_path: Path) -> None:
    from cloudpulse.data import download_microsoft

    target = tmp_path / "raw"
    with mock.patch.object(
        download_microsoft.urllib.request, "urlopen", return_value=_FakeResponse(_fake_archive(60))
    ):
        assert cli.main(["-q", "download", "--output", str(target)]) == 0

    provenance = json.loads((target / "provenance.json").read_text())
    assert provenance["csv_files"] == 60
    assert provenance["source_commit"] == download_microsoft.SOURCE_COMMIT
    assert not (target / "README.md").exists()  # only the data directory is extracted


def test_download_rejects_unexpected_inventory_and_existing_target(tmp_path: Path) -> None:
    from cloudpulse.data import download_microsoft

    with mock.patch.object(
        download_microsoft.urllib.request, "urlopen", return_value=_FakeResponse(_fake_archive(3))
    ):
        with pytest.raises(ValueError, match="Unexpected source inventory"):
            download_microsoft.download_dataset(tmp_path / "raw")

    existing = tmp_path / "exists"
    existing.mkdir()
    with pytest.raises(FileExistsError):
        download_microsoft.download_dataset(existing)


def test_legacy_entry_points_delegate_to_cli(synthetic_data_dir: Path, tmp_path: Path) -> None:
    from cloudpulse.data import audit_microsoft

    output = tmp_path / "audit.json"
    argv = ["audit_microsoft", "--data", str(synthetic_data_dir), "--output", str(output)]
    with mock.patch("sys.argv", argv), pytest.raises(SystemExit) as exit_info:
        audit_microsoft.main()
    assert exit_info.value.code == 0
    assert output.exists()
