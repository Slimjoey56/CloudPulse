# Detector Comparison: Point- and Event-Level Results

## Run provenance

- Dataset: Microsoft Cloud Monitoring Dataset, pinned commit `6a07a53c2fac495fb6831811df4c980d6c04bd10`, prepared modelling view (60 series).
- Split: per-series chronological 60/20/20. All metrics below are on the **test** partition (45,051 rows), which was never used for fitting or threshold selection.
- Threshold: the predeclared 3.5 for every detector.
- Command: `cloudpulse compare` (deterministic; repeated runs give identical results).

The static and rolling point-level counts match the earlier published reports exactly (TP/FP/FN 319/2,594/208 and 301/1,923/275). The new shared evaluator therefore reproduces the original one.

## Results

| Detector | Coverage | Precision | Recall | F1 | Event recall | Median delay (points) | False alarms per 1,000 points |
|---|---:|---:|---:|---:|---:|---:|---:|
| Static robust z-score | 84.7% | 11.0% | 60.5% | 18.5% | 92.4% | 1 | 5.8 |
| Causal rolling z-score | 91.7% | 13.5% | 52.3% | 21.5% | 97.0% | 1 | 12.0 |
| Isolation Forest | 84.7% | 7.3% | 81.9% | 13.4% | 98.5% | 1 | 19.5 |

![Detector comparison](../figures/detector_comparison.png)

Event-level detail (66 labelled test events):

| Detector | Events detected | Alarms raised | False alarms | Alarm precision |
|---|---:|---:|---:|---:|
| Static robust z-score | 61 | 341 | 260 | 23.8% |
| Causal rolling z-score | 64 | 620 | 541 | 12.7% |
| Isolation Forest | 65 | 953 | 879 | 7.8% |

With per-series thresholds selected on validation data, the Isolation Forest reaches precision 10.4%, recall 77.2% and F1 18.3%. That tuned F1 is close to the static baseline's (19.5%) but no better. As with the other detectors, 36 series had no validation anomalies and kept the default threshold.

## Findings

1. **No detector is uniformly best; each wins on a different axis.**
   - The **Isolation Forest** catches the most anomalous points (recall 81.9%) and misses only 1 of 66 events, but at the cost of the most false alarms.
   - The **causal rolling detector** has the best point-level precision and F1.
   - The **static baseline** raises by far the fewest false alarms (5.8 per 1,000 points) and has the highest alarm precision.
2. **Point-level and event-level metrics can rank detectors in opposite orders.** The rolling detector has *fewer* false-positive points than the static baseline (1,923 vs 2,594) but *more than twice as many* false alarms (541 vs 260). The static detector's false positives come in long runs, which count as few alarms; the rolling detector's are short and scattered. For an on-call engineer, alarms matter more than points, which is why event metrics were added.
3. **Adaptive references can lose sustained anomalies.** In the example below, the rolling detector stops alerting partway through a long anomalous episode, because its 60-point window absorbs the new level and treats it as normal. The static baseline and Isolation Forest keep alerting.
4. **Most events are caught on their second labelled point.** For every detector the most common detection delay is 1 observation, and the median event lasts 6 observations. In many events the first labelled point does not yet show an extreme value. This is a property of how the episodes are labelled rather than a lag in the detectors.

![Example series with alerts](../figures/example_series_alerts.png)

## Limitations

- Precision is low for every detector, so none is suitable for production alerting as configured.
- Results pool 60 heterogeneous series; per-series behaviour varies widely (see the per-series sections of each JSON report).
- Event matching requires an alert *inside* the labelled event. It gives no credit for early warnings just before an event, and no tolerance window is applied.
- Only one Isolation Forest configuration was evaluated. A feature or hyperparameter search would need a separate, predeclared protocol that uses validation data only.

## Next steps

- Per-series error analysis: which series drive the false alarms.
- Alarm suppression (for example, a minimum gap between alarms) evaluated on validation data.
- A forecasting baseline for the workload signals.
