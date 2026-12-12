# CloudPulse

**Anomaly detection for cloud service telemetry, built as a reproducible research project.**

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-150458?logo=pandas&logoColor=white)
![pytest](https://img.shields.io/badge/tests-pytest-0A9EDC?logo=pytest&logoColor=white)
![Ruff](https://img.shields.io/badge/lint-ruff-D7FF64?logo=ruff&logoColor=black)
![mypy](https://img.shields.io/badge/types-mypy-2A6DB2)
![GitHub Actions](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)

CloudPulse studies how well simple, explainable detectors can flag unusual behaviour in real cloud service metrics such as request rates, database activity and latency. It uses the expert-labelled **Microsoft Cloud Monitoring Dataset** (60 time series) and follows strict evaluation rules: chronological splits, a baseline for every model, no tuning on test data, and every result recorded, including the weak ones.

## Results so far

Both detectors were evaluated on the held-out final 20% of each series (45,051 test rows), with a threshold fixed at 3.5 before evaluation.

| Detector | Scoring coverage | Precision | Recall | F1 |
|---|---:|---:|---:|---:|
| Static robust z-score (baseline) | 84.7% | 10.9% | 60.5% | 18.6% |
| **Causal rolling robust z-score** | **91.7%** | **13.5%** | 52.3% | **21.5%** |

**Key findings**

- The rolling detector, which only looks at the previous 60 observations, scores 7 points more of the data and cuts false alarms by 26% (2,594 → 1,923), at the cost of some recall.
- Tuning thresholds per series on validation data helped the static baseline slightly (F1 18.6% → 19.5%) but *hurt* the rolling detector (21.5% → 16.8%). Threshold tuning did not transfer reliably to later data.
- Precision is still low for both detectors, so neither is ready for production alerting. That gap is what the next stages of the project target.

Full write-ups: [baseline results](docs/research/ROBUST_ZSCORE_BASELINE_RESULTS.md) · [rolling detector results](docs/research/CAUSAL_ROLLING_DETECTOR_RESULTS.md)

## How it works

```mermaid
flowchart LR
    A[Pinned dataset download] --> B[Load 60 series<br/>+ CSVW metadata]
    B --> C[Validate timestamps,<br/>values and labels]
    C --> D[Data-quality audit<br/>duplicates & conflicts]
    D --> E[Modelling view<br/>exact copies collapsed,<br/>conflicts excluded]
    E --> F[Chronological<br/>60/20/20 split]
    F --> G[Detectors<br/>static & rolling z-score]
    G --> H[Evaluation report<br/>generated in CI]
```

- **Reproducible data:** the dataset is downloaded at a pinned commit, so every run uses identical inputs. Raw data is never committed.
- **Careful data handling:** a quality audit found exact-duplicate rows and conflicting readings for the same timestamp. Exact copies are collapsed and unresolved conflicts are excluded ([investigation](docs/data/DUPLICATE_RECORD_INVESTIGATION.md), [policy](docs/data/MODELLING_VIEW_POLICY.md)).
- **No look-ahead:** the rolling detector only uses past observations and resets after gaps in the data.
- **Experiments run in CI:** GitHub Actions downloads the data, runs the audit, the exploration and both evaluations, and stores the reports as build artifacts.

## Engineering quality

- `src/` package layout with typed code (mypy)
- 33 unit tests (pytest, with coverage)
- Linting and formatting with Ruff
- CI workflow that runs all of the above on every push
- Design and research documentation in [`docs/`](docs)

## Getting started

Requires Python 3.11 or later.

```bash
git clone https://github.com/Slimjoey56/CloudPulse.git
cd CloudPulse
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Run the pipeline:

```bash
python -m cloudpulse.data.download_microsoft          # fetch the pinned dataset
python -m cloudpulse.data.audit_microsoft             # data-quality report
python -m cloudpulse.data.explore_microsoft           # per-series summaries
python -m cloudpulse.data.evaluate_microsoft_baseline # detector evaluation
```

Reports are written to `reports/generated/`. Run the quality checks with:

```bash
ruff check . && ruff format --check . && mypy src && pytest
```

## Project structure

```text
CloudPulse/
├── src/cloudpulse/
│   ├── data/         # download, loading, audit, preparation, detectors, evaluation
│   └── telemetry/    # telemetry record schema and validation
├── tests/            # unit tests
├── docs/
│   ├── architecture/ # system design
│   ├── data/         # dataset card, governance, duplicate investigation
│   └── research/     # research plan, protocols and results
└── .github/workflows/quality.yml
```

## Documentation

| Topic | Document |
|---|---|
| Research plan | [RESEARCH_PLAN.md](docs/research/RESEARCH_PLAN.md) |
| Architecture | [ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md) |
| Why this dataset | [DATASET_DECISION.md](docs/data/DATASET_DECISION.md) · [dataset card](docs/data/DATASET_CARD_MICROSOFT.md) |
| Exploratory findings | [EXPLORATORY_FINDINGS.md](docs/research/EXPLORATORY_FINDINGS.md) |
| Baseline protocol and results | [protocol](docs/research/ROBUST_ZSCORE_BASELINE.md) · [results](docs/research/ROBUST_ZSCORE_BASELINE_RESULTS.md) |
| Rolling detector protocol and results | [protocol](docs/research/CAUSAL_ROLLING_DETECTOR.md) · [results](docs/research/CAUSAL_ROLLING_DETECTOR_RESULTS.md) |
| Data governance | [DATA_GOVERNANCE.md](docs/data/DATA_GOVERNANCE.md) |
| Roadmap | [ROADMAP.md](docs/ROADMAP.md) |
| Contributing | [CONTRIBUTING.md](CONTRIBUTING.md) |

## Roadmap

- [x] Pinned data acquisition, validation and quality audit
- [x] Exploratory analysis per series
- [x] Static robust z-score baseline
- [x] Causal rolling detector with validation-only threshold selection
- [ ] Per-series error analysis and event-level metrics (detection delay, alert counts)
- [ ] Forecasting baseline for workload signals
- [ ] Learned models (for example Isolation Forest and LSTM autoencoder) compared against these baselines

## Scope

The Microsoft dataset covers service-level signals, not CPU or memory utilisation, so this phase does not make claims about root-cause analysis or capacity prediction. CloudPulse is a research prototype; it does not change any infrastructure automatically.

## Author

**Jehosaphat Brobbey Impiani**: Computer Science graduate, AWS Certified Solutions Architect – Associate
[GitHub](https://github.com/Slimjoey56) · [LinkedIn](https://www.linkedin.com/in/jehosaphat-brobbey-impiani-9797b8252/)

No license has been chosen yet, so default copyright applies.
