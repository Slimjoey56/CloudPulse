# Isolation Forest Detector: Protocol

## Purpose

Test whether a learned, multi-feature detector improves on the two robust z-score baselines when it is evaluated under exactly the same protocol.

## Model

Isolation Forest isolates observations with random axis-aligned splits. Anomalous points tend to be isolated in fewer splits, so they receive higher anomaly scores. The model is unsupervised: labels are never used for fitting.

Implementation: `cloudpulse.detectors.isolation_forest` (scikit-learn `IsolationForest`).

## Features

All features at time *t* use the value at *t* and strictly earlier observations only:

| Feature | Definition | Captures |
|---|---|---|
| `value` | raw measurement | absolute level |
| `delta` | value − previous value | sudden jumps |
| `deviation` | value − median of the preceding 60 observations | departure from recent behaviour |

A row is unscored if it has a missing value or fewer than 20 prior observations.

## Fitting

- One model per series, because the series measure different quantities on different scales.
- Fitted only on complete feature rows in that series' **training** partition (first 60%).
- `n_estimators = 200`, `random_state = 42`. scikit-learn defaults are used for everything else, including `contamination="auto"`. That setting does not affect the scores used here.

## Scoring and threshold

Raw Isolation Forest scores have no natural threshold. Each series' scores (negated `score_samples`, so higher means more anomalous) are standardised against the median and `1.4826 × MAD` of that series' *training* scores, with an IQR fallback. A series whose training scores are constant is unscorable.

After standardisation, the predeclared threshold of **3.5** has the same meaning as for the z-score detectors: "3.5 robust standard deviations more anomalous than typical training behaviour". The scoring is one-sided: only unusually *high* anomaly scores raise alerts.

## Evaluation

Identical to the baselines: per-series chronological 60/20/20 split, results at the fixed threshold, and a second result with per-series thresholds selected by validation F1 from the predeclared grid. Test labels are never used for any choice. Event-level metrics are added for every detector (see [DETECTOR_COMPARISON_RESULTS.md](DETECTOR_COMPARISON_RESULTS.md)).

## Fixed before evaluation

The feature set, window length, minimum history, number of trees, random seed, standardisation and threshold were chosen when the detector was written, before it was run on the dataset, and none of them was changed after the results were seen.

## Reproduction

```bash
cloudpulse compare
```

This writes `reports/generated/microsoft_isolation_forest.json` (full per-series report) and `reports/generated/detector_comparison.json` / `.md`.
