# Changelog

All notable changes to CloudPulse are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.2.0] - 2026-12-12

### Added
- **Isolation Forest detector** on causal window features, fitted per series on training data only, with scores standardised against training behaviour ([protocol](docs/research/ISOLATION_FOREST.md)).
- **Event-level metrics**: event recall, detection delay, alarms, false alarms and false alarms per 1,000 points (`cloudpulse.evaluation.events`).
- **Detector comparison** of all three detectors under one protocol ([results](docs/research/DETECTOR_COMPARISON_RESULTS.md)).
- **Unified CLI**: `cloudpulse download | audit | explore | evaluate | compare | figures`, with `-v/-q` logging control.
- Documentation figures generated from the real dataset (`cloudpulse figures`).
- Makefile, Dockerfile, pre-commit hooks and this changelog.
- Tests for the downloader (mocked network), CLI, comparison, figures, events and Isolation Forest. Coverage is now 93% (from 61%), with an 85% minimum enforced in CI.

### Changed
- Detectors moved from `cloudpulse.data.baselines` to `cloudpulse.detectors.robust`. The old import path still works.
- A shared `evaluate_precomputed_scores` evaluates any detector's scores; it reproduces the earlier reports exactly.
- Command-line output now uses `logging` instead of `print`.
- CI tests on Python 3.11 and 3.12 and publishes the comparison report and figures as artifacts.

### Unchanged
- All previously published baseline results; they reproduce exactly.

## [0.1.0] - 2026-11-13

### Added
- Pinned dataset acquisition with provenance manifest, loader and validation.
- Data-quality audit, duplicate investigation and conservative modelling view.
- Per-series exploratory analysis.
- Static robust z-score baseline and causal rolling robust detector with validation-only threshold selection.
- Research, data-governance and architecture documentation.
