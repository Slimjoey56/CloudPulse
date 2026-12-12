"""Evaluate the static and causal rolling robust z-score detectors.

Backward-compatible entry point; equivalent to ``cloudpulse evaluate``.
"""

from __future__ import annotations

import sys

from cloudpulse.cli import main as cli_main


def main() -> None:
    raise SystemExit(cli_main(["evaluate", *sys.argv[1:]]))


if __name__ == "__main__":
    main()
