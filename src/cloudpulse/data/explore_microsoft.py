"""Generate per-series exploratory summaries for the prepared Microsoft dataset.

Backward-compatible entry point; equivalent to ``cloudpulse explore``.
"""

from __future__ import annotations

import sys

from cloudpulse.cli import main as cli_main


def main() -> None:
    raise SystemExit(cli_main(["explore", *sys.argv[1:]]))


if __name__ == "__main__":
    main()
