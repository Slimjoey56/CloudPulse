# Calibrated Thresholds and Pre-Test Refit

**Result:** choosing one threshold per detector on validation data, then refitting on all data before the test period, raises test precision for all three detectors. The Isolation Forest goes from 7.3% to 44.2%. The cost is lower event recall for two of the three detectors.

Run it with `cloudpulse calibrate` (report: `reports/generated/calibrated_comparison.json`).

## Question

Every detector in the [comparison](DETECTOR_COMPARISON_RESULTS.md) had precision below 14%, so roughly nine alerts in ten were false. Can precision be raised without using test labels?

## Diagnosis

Two causes were found before any new method was tried.

1. **False positives are concentrated.** At the shared threshold, 5 of the 60 series produce 74% to 88% of each detector's test false positives. Most of those false positives fall in series with no labelled test anomaly at all. The detectors are alerting continuously after a lasting change in normal behaviour, not on real incidents.
2. **One threshold does not mean the same thing for every detector.** A robust z-score of 3.5 and a standardised Isolation Forest score of 3.5 are different amounts of evidence, so a single shared threshold is too low for some detectors.

## Protocol

The protocol has two stages. Neither stage reads test labels or test values.

1. **Calibrate.** Fit each detector on the first 60% of every series and score the next 20% (validation). Choose the one pooled threshold, from a grid of 2.5 to 10.0 in steps of 0.5, that gives the best validation F1. Ties go to the higher threshold.
2. **Refit and test.** Refit on the first 80% of every series (training plus validation, without labels), score the final 20% and alert at the threshold from stage 1.

Stage 2 copies what an operator would do before going live: use all the history available, not only the oldest part of it. The causal rolling detector has no fitted reference, so only its threshold changes.

## Results

Test period: 45,051 points, 66 labelled events.

| Detector | Threshold | Precision | Recall | F1 | Event recall | False alarms per 1,000 points |
|---|---:|---:|---:|---:|---:|---:|
| Static robust z-score, shared protocol | 3.5 | 11.0% | 60.5% | 18.5% | 92.4% | 5.8 |
| Static robust z-score, **calibrated** | 3.5 | **25.0%** | 61.3% | **35.5%** | 92.4% | 6.4 |
| Causal rolling z-score, shared protocol | 3.5 | 13.5% | 52.3% | 21.5% | 97.0% | 12.0 |
| Causal rolling z-score, **calibrated** | 5.5 | **21.7%** | 43.6% | **29.0%** | 86.4% | **4.7** |
| Isolation Forest, shared protocol | 3.5 | 7.3% | 81.9% | 13.4% | 98.5% | 19.5 |
| Isolation Forest, **calibrated** | 8.0 | **44.2%** | 46.6% | **45.4%** | 83.3% | **3.0** |

## What the results show

- **The refit does most of the work for the static detector.** Its validation-chosen threshold is the same 3.5, yet precision more than doubles, because a reference that includes recent history no longer treats the new normal as anomalous. Event recall is unchanged.
- **The Isolation Forest benefits from both changes.** It now has the best precision, F1 and false-alarm rate of any detector in the project.
- **Precision costs incidents.** Calibrated Isolation Forest detects 55 of 66 events, down from 65. The calibrated rolling detector detects 57, down from 64. An operator who cannot miss incidents may still prefer the uncalibrated Isolation Forest.
- **The static detector keeps its event recall** (61 of 66 events) with a small rise in false alarms per 1,000 points (5.8 to 6.4), so it is the safest default when missed incidents are expensive.

## Ideas that did not work

All three were rejected. They are recorded so they are not tried again by accident.

| Idea | What it does | Outcome |
|---|---|---|
| Persistence | Alert only after 2 or 3 consecutive high scores | Rejected on validation: event recall fell sharply, to as low as 22%, because many labelled events are only a few points long. |
| Alert-rate cap | Stop alerting when most of the recent window is already alerting | Rejected on validation: point recall fell to about 12% to 21% in the best settings, because real incidents can also be long. |
| Majority vote | Alert when at least 2 of the 3 detectors agree, at 3.5 | Best false-alarm rate among high-recall options on validation, but on the test set precision was 9.7%, below the rolling detector's 13.5%. |

## Limitations

- **The test set has now been read more than once.** The majority vote and several candidate settings of this protocol were checked on the test period while the method was developed. The calibrated figures are therefore somewhat optimistic compared with a single untouched test evaluation, and a fresh hold-out would be needed to confirm them.
- **One pooled threshold per detector.** Series with very different behaviour share it. Per-series thresholds were tried earlier and overfitted, because only 21 of the 60 series contain a labelled anomaly in validation.
- **The threshold is chosen with a model fitted on 60% of each series and applied to a model refitted on 80%.** The score scale is standardised against training behaviour in both cases, but the two models are not identical.
- **One chronological split.** Results may differ with other split points.
