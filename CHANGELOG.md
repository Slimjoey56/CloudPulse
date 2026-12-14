# Changelog

All notable changes to CloudPulse are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.3.0] - 2026-12-14

### Added
- **Calibrated protocol** (`cloudpulse calibrate`, `cloudpulse.evaluation.calibration`): one pooled threshold per detector chosen by validation F1, then a refit on all pre-test data (no labels) before scoring the test period ([results](docs/research/CALIBRATED_THRESHOLDS.md)).
- Test precision rises for every detector: Isolation Forest 7.3% to 44.2%, static z-score 11.0% to 25.0%, rolling z-score 13.5% to 21.7%. Event recall falls for the Isolation Forest (98.5% to 83.3%) and the rolling detector (97.0% to 86.4%).
- Documented error analysis showing that 5 of 60 series cause most false positives.
- Negative results for alert persistence, an alert-rate cap and a majority vote.
- 7 tests for the calibration module, including a check that rewriting test labels cannot change the chosen threshold. Coverage is now 94%.

### Changed
- CI and `make pipeline` now run the calibrated comparison as well.

### Unchanged
- The shared-protocol comparison and all earlier results; they reproduce exactly.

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
