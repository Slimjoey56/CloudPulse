"""Backward-compatible import path.

The detectors moved to :mod:`cloudpulse.detectors.robust`. This module re-exports
them so existing notebooks, scripts and documentation keep working.
"""

from cloudpulse.detectors.robust import (  # noqa: F401
    DEFAULT_THRESHOLD,
    build_causal_rolling_report,
    build_robust_zscore_report,
    causal_rolling_scores,
    chronological_split,
    evaluate_precomputed_scores,
    static_robust_scores,
)
