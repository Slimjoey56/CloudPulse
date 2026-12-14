"""Command-line interface: ``cloudpulse <command> [options]``.

Commands
--------
download   Fetch the pinned Microsoft Cloud Monitoring Dataset snapshot.
audit      Write the descriptive data-quality report.
explore    Write per-series exploratory summaries.
evaluate   Evaluate the static and causal rolling robust z-score detectors.
compare    Compare every detector with point- and event-level metrics.
calibrate  Choose thresholds on validation, refit on pre-test data, evaluate on test.
figures    Render the README/documentation figures.

Run ``cloudpulse <command> --help`` for the options of each command.
"""

from __future__ import annotations

import argparse
import json
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

logger = logging.getLogger("cloudpulse")

DEFAULT_DATA = Path("data/raw/microsoft_cloud_monitoring")
REPORT_DIR = Path("reports/generated")


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=float) + "\n", encoding="utf-8")
    logger.info("Wrote %s", path)


def _load_prepared(data_dir: Path):  # type: ignore[no-untyped-def]
    """Load the raw dataset and return (prepared_frame, preparation_report)."""
    # Imported lazily so `cloudpulse --help` stays fast and works without pandas loaded.
    from cloudpulse.data.microsoft import load_microsoft_series
    from cloudpulse.data.preparation import prepare_microsoft_model_frame

    logger.info("Loading dataset from %s", data_dir)
    return prepare_microsoft_model_frame(load_microsoft_series(data_dir))


# --- command handlers -------------------------------------------------------


def run_download(args: argparse.Namespace) -> None:
    from cloudpulse.data.download_microsoft import download_dataset

    manifest = download_dataset(args.output)
    logger.info(
        "Downloaded %s CSV and %s metadata files (commit %s)",
        manifest["csv_files"],
        manifest["metadata_files"],
        manifest["source_commit"],
    )


def run_audit(args: argparse.Namespace) -> None:
    from cloudpulse.data.audit_microsoft import build_audit_report
    from cloudpulse.data.microsoft import load_microsoft_series

    report = build_audit_report(load_microsoft_series(args.data))
    _write_json(args.output, report)
    logger.info(
        "Rows: %s | series: %s | missing: %s | anomaly points: %s",
        report["row_count"],
        report["series_count"],
        report["missing_value_count"],
        report["anomaly_points"],
    )


def run_explore(args: argparse.Namespace) -> None:
    from cloudpulse.data.exploration import build_exploration_report

    frame, preparation = _load_prepared(args.data)
    report = build_exploration_report(frame)
    report["preparation"] = preparation
    _write_json(args.output, report)
    logger.info("Series: %s | prepared rows: %s", report["series_count"], report["row_count"])


def run_evaluate(args: argparse.Namespace) -> None:
    from cloudpulse.detectors.robust import build_causal_rolling_report, build_robust_zscore_report

    frame, preparation = _load_prepared(args.data)
    reports = {
        "Static robust z-score": (args.output, build_robust_zscore_report(frame)),
        "Causal rolling detector": (
            args.rolling_output,
            build_causal_rolling_report(
                frame,
                window=args.rolling_window,
                min_periods=args.rolling_min_periods,
                max_gap_factor=args.max_gap_factor,
            ),
        ),
    }
    for name, (path, report) in reports.items():
        report["preparation"] = preparation
        _write_json(path, report)
        fixed, tuned = report["test_micro_metrics"], report["validation_tuned_test_micro_metrics"]
        logger.info(
            "%s: coverage %.4f | fixed P %.4f R %.4f F1 %.4f | tuned P %.4f R %.4f F1 %.4f",
            name,
            report["test_scoring_coverage"],
            fixed["precision"],
            fixed["recall"],
            fixed["f1"],
            tuned["precision"],
            tuned["recall"],
            tuned["f1"],
        )


def run_compare(args: argparse.Namespace) -> None:
    from cloudpulse.detectors.isolation_forest import build_isolation_forest_report
    from cloudpulse.evaluation.compare import build_comparison_report, comparison_markdown

    frame, preparation = _load_prepared(args.data)
    comparison = build_comparison_report(frame, threshold=args.threshold)
    comparison["preparation"] = preparation
    _write_json(args.output, comparison)

    markdown_path = args.output.with_suffix(".md")
    markdown_path.write_text(comparison_markdown(comparison), encoding="utf-8")
    logger.info("Wrote %s", markdown_path)

    # The full per-series Isolation Forest report mirrors the other detector reports.
    if_report = build_isolation_forest_report(frame, threshold=args.threshold)
    if_report["preparation"] = preparation
    _write_json(args.isolation_forest_output, if_report)
    print(comparison_markdown(comparison), end="")


def run_calibrate(args: argparse.Namespace) -> None:
    from cloudpulse.evaluation.calibration import build_calibrated_report, calibrated_markdown

    frame, preparation = _load_prepared(args.data)
    report = build_calibrated_report(frame)
    report["preparation"] = preparation
    _write_json(args.output, report)

    markdown_path = args.output.with_suffix(".md")
    markdown_path.write_text(calibrated_markdown(report), encoding="utf-8")
    logger.info("Wrote %s", markdown_path)
    print(calibrated_markdown(report), end="")


def run_figures(args: argparse.Namespace) -> None:
    from cloudpulse.visualisation import render_all_figures

    frame, _ = _load_prepared(args.data)
    for path in render_all_figures(frame, args.output_dir):
        logger.info("Wrote %s", path)


# --- parser -----------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cloudpulse",
        description="Reproducible anomaly detection research on cloud service telemetry.",
    )
    verbosity = parser.add_mutually_exclusive_group()
    verbosity.add_argument("-v", "--verbose", action="store_true", help="show debug logging")
    verbosity.add_argument("-q", "--quiet", action="store_true", help="only show warnings")
    commands = parser.add_subparsers(dest="command", required=True, metavar="<command>")

    def data_option(sub: argparse.ArgumentParser) -> None:
        sub.add_argument(
            "--data",
            type=Path,
            default=DEFAULT_DATA,
            help=f"dataset directory (default: {DEFAULT_DATA})",
        )

    download = commands.add_parser("download", help="fetch the pinned dataset snapshot")
    download.add_argument("--output", type=Path, default=DEFAULT_DATA)
    download.set_defaults(handler=run_download)

    audit = commands.add_parser("audit", help="write the data-quality report")
    data_option(audit)
    audit.add_argument(
        "--output", type=Path, default=REPORT_DIR / "microsoft_cloud_monitoring_audit.json"
    )
    audit.set_defaults(handler=run_audit)

    explore = commands.add_parser("explore", help="write per-series exploratory summaries")
    data_option(explore)
    explore.add_argument(
        "--output", type=Path, default=REPORT_DIR / "microsoft_cloud_monitoring_exploration.json"
    )
    explore.set_defaults(handler=run_explore)

    evaluate = commands.add_parser("evaluate", help="evaluate the robust z-score detectors")
    data_option(evaluate)
    evaluate.add_argument(
        "--output", type=Path, default=REPORT_DIR / "microsoft_robust_zscore_baseline.json"
    )
    evaluate.add_argument(
        "--rolling-output", type=Path, default=REPORT_DIR / "microsoft_causal_rolling_detector.json"
    )
    evaluate.add_argument("--rolling-window", type=int, default=60)
    evaluate.add_argument("--rolling-min-periods", type=int, default=20)
    evaluate.add_argument("--max-gap-factor", type=float, default=3.0)
    evaluate.set_defaults(handler=run_evaluate)

    compare = commands.add_parser("compare", help="compare all detectors, incl. event metrics")
    data_option(compare)
    compare.add_argument("--threshold", type=float, default=3.5)
    compare.add_argument("--output", type=Path, default=REPORT_DIR / "detector_comparison.json")
    compare.add_argument(
        "--isolation-forest-output",
        type=Path,
        default=REPORT_DIR / "microsoft_isolation_forest.json",
    )
    compare.set_defaults(handler=run_compare)

    calibrate = commands.add_parser(
        "calibrate", help="validation-chosen thresholds, refit before the test period"
    )
    data_option(calibrate)
    calibrate.add_argument("--output", type=Path, default=REPORT_DIR / "calibrated_comparison.json")
    calibrate.set_defaults(handler=run_calibrate)

    figures = commands.add_parser("figures", help="render documentation figures")
    data_option(figures)
    figures.add_argument("--output-dir", type=Path, default=Path("docs/figures"))
    figures.set_defaults(handler=run_figures)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    level = logging.DEBUG if args.verbose else logging.WARNING if args.quiet else logging.INFO
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    args.handler(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
