# CloudPulse

**Anomaly detection for cloud service telemetry, built as a reproducible research project.**

[![Python quality](https://github.com/Slimjoey56/CloudPulse/actions/workflows/quality.yml/badge.svg)](https://github.com/Slimjoey56/CloudPulse/actions/workflows/quality.yml)
![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB?logo=python&logoColor=white)
![Coverage](https://img.shields.io/badge/coverage-94%25-brightgreen)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?logo=scikitlearn&logoColor=white)
![Ruff](https://img.shields.io/badge/lint-ruff-D7FF64?logo=ruff&logoColor=black)
![mypy](https://img.shields.io/badge/types-mypy-2A6DB2)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)

CloudPulse compares anomaly detectors on real cloud service metrics, such as request rates, database activity and latency, from the expert-labelled **Microsoft Cloud Monitoring Dataset** (60 time series). Every detector follows the same strict protocol: chronological splits, fitting on training data only, thresholds chosen without test labels, and every result recorded, including the unflattering ones.

## Results

**Headline:** calibrating each detector on validation data and refitting on all pre-test data raised Isolation Forest precision from **7.3% to 44.2%** and cut its false alarms from 19.5 to **3.0 per 1,000 points**, at the cost of missing more incidents. No test labels were used to choose anything.

Test period: the final 20% of every series (45,051 points, 66 labelled anomaly events).

**Calibrated protocol** (`cloudpulse calibrate`): one threshold per detector chosen by validation F1, then a refit on training plus validation data before scoring the test period.

| Detector | Threshold | Precision | Recall | F1 | Event recall | False alarms per 1,000 points |
|---|---:|---:|---:|---:|---:|---:|
| Static robust z-score | 3.5 | 25.0% | **61.3%** | 35.5% | **92.4%** | 6.4 |
| Causal rolling robust z-score | 5.5 | 21.7% | 43.6% | 29.0% | 86.4% | 4.7 |
| Isolation Forest (causal features) | 8.0 | **44.2%** | 46.6% | **45.4%** | 83.3% | **3.0** |

**Shared protocol** (`cloudpulse compare`): every detector fitted on training data only and alerting at the same predeclared threshold of 3.5.

| Detector | Precision | Recall | F1 | Event recall | False alarms per 1,000 points |
|---|---:|---:|---:|---:|---:|
| Static robust z-score (baseline) | 11.0% | 60.5% | 18.5% | 92.4% | **5.8** |
| Causal rolling robust z-score | **13.5%** | 52.3% | **21.5%** | 97.0% | 12.0 |
| Isolation Forest (causal features) | 7.3% | **81.9%** | 13.4% | **98.5%** | 19.5 |

![Detector comparison](docs/figures/detector_comparison.png)

**What the results show**

- **Most false alarms came from stale references.** Five of the 60 series produced 74% to 88% of each detector's false positives, mostly after a lasting change in normal behaviour. Refitting on recent history before the test period fixes much of this: the static detector's precision more than doubles with no loss of event recall.
- **One shared threshold was too low for some detectors.** Validation picked 8.0 for the Isolation Forest and 5.5 for the rolling detector.
- **Precision costs incidents.** The calibrated Isolation Forest detects 55 of 66 events, against 65 before. When a missed incident is expensive, the calibrated static detector (61 of 66) or the uncalibrated Isolation Forest is the better choice.
- **Point metrics alone can mislead.** Under the shared protocol the rolling detector has fewer false-positive *points* than the baseline but more than twice as many false *alarms* (541 vs 260), because its errors are scattered. Event-level metrics were added for exactly this reason.
- **Adaptive windows can forget sustained incidents.** In the example below, the rolling detector stops alerting during a long anomalous episode, because its window absorbs the new level.
- **Three other ideas failed** (alert persistence, an alert-rate cap and a majority vote) and are recorded with the calibration results.

![Telemetry with labelled anomalies and each detector's alerts](docs/figures/example_series_alerts.png)

Full write-up: [calibrated thresholds](docs/research/CALIBRATED_THRESHOLDS.md) · [detector comparison](docs/research/DETECTOR_COMPARISON_RESULTS.md) · [Isolation Forest protocol](docs/research/ISOLATION_FOREST.md) · [baseline results](docs/research/ROBUST_ZSCORE_BASELINE_RESULTS.md) · [rolling detector results](docs/research/CAUSAL_ROLLING_DETECTOR_RESULTS.md)

## How it works

```mermaid
flowchart LR
    A[Pinned dataset download<br/>+ provenance manifest] --> B[Load & validate<br/>60 series]
    B --> C[Quality audit<br/>duplicates & conflicts]
    C --> D[Modelling view]
    D --> E[Chronological<br/>60/20/20 split]
    E --> F1[Static z-score]
    E --> F2[Rolling z-score]
    E --> F3[Isolation Forest]
    F1 & F2 & F3 --> G[Shared evaluator<br/>point + event metrics]
    F1 & F2 & F3 --> C2[Calibrate thresholds on validation<br/>refit on pre-test data]
    C2 --> G
    G --> H[Reports & figures<br/>generated in CI]
```

- **Reproducible data:** the dataset is downloaded at a pinned commit, and its SHA-256 and retrieval time are recorded. Raw data is never committed.
- **One evaluator for every detector:** each detector outputs one score per row, and `evaluate_precomputed_scores` applies the identical split, threshold selection and metrics, so comparisons are fair by construction.
- **No look-ahead:** the rolling detector and the Isolation Forest features use only past observations, and tests check that changing a future value never changes a past score.
- **Deterministic:** fixed seeds, so repeated runs give identical numbers.

## Engineering quality

| Practice | How |
|---|---|
| Tests | 58 pytest tests, **94% coverage**, CI fails below 85% |
| Static analysis | Ruff linting and formatting, mypy type checking |
| CI | GitHub Actions on Python 3.11 and 3.12, plus a job that downloads the data, runs the whole pipeline and publishes the reports and figures |
| Packaging | `pyproject.toml`, `src/` layout, one `cloudpulse` command |
| Reproducibility | Pinned data, Dockerfile, Makefile, pre-commit hooks, [changelog](CHANGELOG.md) |
| Documentation | [Research plan](docs/research/RESEARCH_PLAN.md), [architecture](docs/architecture/ARCHITECTURE.md), [dataset card](docs/data/DATASET_CARD_MICROSOFT.md), [data governance](docs/data/DATA_GOVERNANCE.md) |

## Getting started

Requires Python 3.11 or later.

```bash
git clone https://github.com/Slimjoey56/CloudPulse.git
cd CloudPulse
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"

cloudpulse download    # fetch the pinned dataset
cloudpulse compare     # run all detectors and print the comparison table
cloudpulse calibrate   # calibrated thresholds and pre-test refit
```

Every command:

```text
cloudpulse download   fetch the pinned dataset snapshot
cloudpulse audit      write the data-quality report
cloudpulse explore    write per-series exploratory summaries
cloudpulse evaluate   evaluate the robust z-score detectors
cloudpulse compare    compare all detectors, including event metrics
cloudpulse calibrate  validation-chosen thresholds with a refit before the test period
cloudpulse figures    regenerate the documentation figures
```

Shortcuts: `make pipeline` runs everything, `make check` runs every quality gate, and `make help` lists the rest. Reports are written to `reports/generated/`.

With Docker:

```bash
docker build -t cloudpulse .
docker run --rm -v "$PWD/data:/app/data" -v "$PWD/reports:/app/reports" cloudpulse download
docker run --rm -v "$PWD/data:/app/data" -v "$PWD/reports:/app/reports" cloudpulse compare
```

## Project structure

```text
CloudPulse/
├── src/cloudpulse/
│   ├── cli.py            # `cloudpulse` command
│   ├── data/             # download, loading, validation, audit, preparation
│   ├── detectors/        # robust z-score detectors, Isolation Forest
│   ├── evaluation/       # event metrics, detector comparison, calibration
│   ├── telemetry/        # record schema and validation
│   └── visualisation.py  # documentation figures
├── tests/                # unit and end-to-end tests (synthetic data, mocked network)
├── docs/                 # research protocols and results, data docs, architecture, figures
├── Dockerfile · Makefile · CHANGELOG.md
└── .github/workflows/quality.yml
```

## Roadmap

- [x] Pinned data acquisition, validation and quality audit
- [x] Exploratory analysis per series
- [x] Static and causal rolling robust z-score detectors
- [x] Isolation Forest under the same protocol
- [x] Event-level metrics (detection delay, false alarms per 1,000 points)
- [x] Error analysis and calibration tuned on validation data ([write-up](docs/research/CALIBRATED_THRESHOLDS.md))
- [ ] Confirm the calibrated results on a fresh hold-out period
- [ ] Forecasting baseline for workload signals
- [ ] Inference API and monitoring dashboard ([full roadmap](docs/ROADMAP.md))

## Scope

The Microsoft dataset covers service-level signals, not CPU or memory utilisation, so this phase makes no claims about root-cause analysis or capacity prediction. CloudPulse is a research prototype; it never changes infrastructure automatically.

## Author

**Jehosaphat Brobbey Impiani**: Computer Science graduate, AWS Certified Solutions Architect – Associate
[GitHub](https://github.com/Slimjoey56) · [LinkedIn](https://www.linkedin.com/in/jehosaphat-brobbey-impiani-9797b8252/)

No license has been chosen yet, so default copyright applies.
